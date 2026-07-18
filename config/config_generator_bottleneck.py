"""This module generates JSON config files for networks in a bottleneck configuration.

(left side) -- bottleneck_left -- bottleneck_right -- (right side)

python config/config_generator_bottleneck.py 9 9 10 10 10 0.0002 1 -d config -o bottleneck_20.json -s 10 -gf 0.99 -mf 0.99
"""

import argparse
import json
import os

from sequence.utils.config_generator import generate_nodes, generate_classical, final_config, router_name_func
from sequence.topology.topology import Topology
from sequence.topology.router_net_topo import RouterNetTopo


parser = argparse.ArgumentParser()
parser.add_argument('left_size', type=int, help='number of nodes on the left side of the bottleneck')
parser.add_argument('right_size', type=int, help='number of nodes on the right side of the bottleneck')
parser.add_argument('memo_size_bottleneck', type=int, help='number of memories on the bottleneck node')
parser.add_argument('memo_size_side', type=int, help='number of memories on the side node')
parser.add_argument('qc_length', type=float, help='distance between nodes (in km)')
parser.add_argument('qc_atten', type=float, help='quantum channel attenuation (in dB/m)')
parser.add_argument('cc_delay', type=float, help='classical channel delay (in ms)')
parser.add_argument('-d', '--directory', type=str, default='tmp', help='name of output directory')
parser.add_argument('-o', '--output', type=str, default='out.json', help='name of output config file')
parser.add_argument('-s', '--stop', type=float, default=float('inf'), help='stop time (in s)')
parser.add_argument('-gf', '--gate_fidelity', type=float, help='fidelity of two-qubit gates')
parser.add_argument('-mf', '--measurement_fidelity', type=float, help='fidelity of measurements')
parser.add_argument('-f', '--formalism', type=str, default='ket_vector', help='quantum state formalism')

args = parser.parse_args()

net_size = args.left_size + args.right_size + 2
output_dict = {}

# templates
output_dict[Topology.ALL_TEMPLATES] = \
    {
        "perfect_memo": {
            "MemoryArray": {
                "fidelity": 1.0,
                "efficiency": 1.0
            }
        },
        "adaptive_protocol": {
            "MemoryArray": {
                "fidelity": 0.95,
                "efficiency": 0.6,
                "coherence_time": 2,
                "decoherence_errors": [0.3333333333333333, 0.3333333333333333, 0.3333333333333333]
            },
            "adaptive_max_memory": 0,
            "encoding_type": "single_heralded",
            "SingleHeraldedBSM": {
                "detectors": [
                    {"efficiency": 0.95},
                    {"efficiency": 0.95}
                ]
            }
        }
    }

router_names = [router_name_func(i) for i in range(net_size)]
bottleneck_left_name  = f'router_{args.left_size}'
bottleneck_right_name = f'router_{args.left_size + 1}'

template = 'adaptive_protocol'
nodes = generate_nodes(router_names, args.memo_size_side, template, args.gate_fidelity, args.measurement_fidelity)
for node in nodes:
    if node[Topology.NAME] in [bottleneck_left_name, bottleneck_right_name]:
        node[RouterNetTopo.MEMO_ARRAY_SIZE] = args.memo_size_bottleneck

# build channels: [(left, bsm, right), ...]
channels = []
bsm_names = []

# left side: router_i <-> BSM <-> bottleneck_left
for i in range(args.left_size):
    bsm_name = f'BSM_{i}_{args.left_size}'
    bsm_names.append(bsm_name)
    channels.append((router_names[i], bsm_name, bottleneck_left_name))

# bottleneck link: bottleneck_left <-> BSM <-> bottleneck_right
bsm_name = f'BSM_{args.left_size}_{args.left_size+1}'
bsm_names.append(bsm_name)
channels.append((bottleneck_left_name, bsm_name, bottleneck_right_name))

# right side: bottleneck_right <-> BSM <-> router_j
for i in range(args.left_size + 2, net_size):
    bsm_name = f'BSM_{args.left_size + 1}_{i}'
    bsm_names.append(bsm_name)
    channels.append((bottleneck_right_name, bsm_name, router_names[i]))

bsm_nodes = [{Topology.NAME: bsm_name,
              Topology.TYPE: RouterNetTopo.BSM_NODE,
              Topology.SEED: i,
              RouterNetTopo.TEMPLATE: template}
             for i, bsm_name in enumerate(bsm_names)]

qchannels = []
cchannels = []
for left_node_name, bsm_name, right_node_name in channels:
    qchannels.append({Topology.SRC: left_node_name,
                      Topology.DST: bsm_name,
                      Topology.DISTANCE: args.qc_length * 1000 / 2,
                      Topology.ATTENUATION: args.qc_atten})
    qchannels.append({Topology.SRC: right_node_name,
                      Topology.DST: bsm_name,
                      Topology.DISTANCE: args.qc_length * 1000 / 2,
                      Topology.ATTENUATION: args.qc_atten})
    for node in [left_node_name, right_node_name]:
        cchannels.append({Topology.SRC: bsm_name,
                          Topology.DST: node,
                          Topology.DISTANCE: args.qc_length * 1000 / 2,
                          Topology.DELAY: int(args.cc_delay * 1e9)})
        cchannels.append({Topology.SRC: node,
                          Topology.DST: bsm_name,
                          Topology.DISTANCE: args.qc_length * 1000 / 2,
                          Topology.DELAY: int(args.cc_delay * 1e9)})

output_dict[Topology.ALL_NODE] = nodes + bsm_nodes
output_dict[Topology.ALL_Q_CHANNEL] = qchannels

router_cchannels = generate_classical(router_names, args.cc_delay)
cchannels += router_cchannels
output_dict[Topology.ALL_C_CHANNEL] = cchannels

final_config(output_dict, args)

path = os.path.join(args.directory, args.output)
output_file = open(path, 'w')
json.dump(output_dict, output_file, indent=4)
