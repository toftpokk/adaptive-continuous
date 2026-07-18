"""This module generates JSON config files for networks in a star configuration.

Help information may also be obtained using the `-h` flag.

Args:
    star_size (int): number of non-center network nodes (network size is star_size+1).
    memo_size_center (int): number of memories on the center node.
    memo_size (int): number of memories per end node.
    qc_length (float): distance between nodes (in km).
    qc_atten (float): quantum channel attenuation (in dB/m).
    cc_delay (float): classical channel delay (in ms).

Optional Args:
    -d --directory (str): name of the output directory (default tmp)
    -o --output (str): name of the output file (default out.json).
    -s --stop (float): simulation stop time (in s) (default infinity).
    -gf --gate_fidelity (float): fidelity of two-qubit gates
    -mf --measurement_fidelity (float): fidelity of measurements

python config/config_generator_star.py 5 20 10 1 0.0002 1 -d config -o star_5.json -s 10 -gf 0.99 -mf 0.99
"""

import argparse
import json
import os

from sequence.utils.config_generator import add_default_args, generate_nodes, generate_classical, final_config, router_name_func
from sequence.topology.topology import Topology
from sequence.topology.router_net_topo import RouterNetTopo


parser = argparse.ArgumentParser()
parser.add_argument('star_size', type=int, help='number of non-center network nodes')
parser.add_argument('memo_size_center', type=int, help='number of memories on center node')
parser = add_default_args(parser)
args = parser.parse_args()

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

router_names = [router_name_func(i) for i in range(args.star_size)]
center_name = "router_center"
router_names.append(center_name)
all_names = router_names  # end nodes first, center last

template = 'adaptive_protocol'
nodes = generate_nodes(all_names, args.memo_size, template, args.gate_fidelity, args.measurement_fidelity)
for node in nodes:
    if node[Topology.NAME] == center_name:
        node[RouterNetTopo.MEMO_ARRAY_SIZE] = args.memo_size_center
        break

# generate bsm nodes (one per end node, connecting to center)
qchannels = []
cchannels = []
bsm_names = ["BSM_" + str(i) for i in range(args.star_size)]
bsm_nodes = [{Topology.NAME: bsm_name,
              Topology.TYPE: RouterNetTopo.BSM_NODE,
              Topology.SEED: i,
              RouterNetTopo.TEMPLATE: template}
             for i, bsm_name in enumerate(bsm_names)]

for node_name, bsm_name in zip(router_names[:-1], bsm_names):  # exclude center
    # qchannels: end node <-> BSM <-> center
    qchannels.append({Topology.SRC: node_name,
                      Topology.DST: bsm_name,
                      Topology.DISTANCE: args.qc_length * 500,
                      Topology.ATTENUATION: args.qc_atten})
    qchannels.append({Topology.SRC: center_name,
                      Topology.DST: bsm_name,
                      Topology.DISTANCE: args.qc_length * 500,
                      Topology.ATTENUATION: args.qc_atten})
    # cchannels
    for node in [node_name, center_name]:
        cchannels.append({Topology.SRC: bsm_name,
                          Topology.DST: node,
                          Topology.DELAY: int(args.cc_delay * 1e9)})
        cchannels.append({Topology.SRC: node,
                          Topology.DST: bsm_name,
                          Topology.DELAY: int(args.cc_delay * 1e9)})

output_dict[Topology.ALL_NODE] = nodes + bsm_nodes
output_dict[Topology.ALL_Q_CHANNEL] = qchannels

# generate classical links between routers
router_cchannels = generate_classical(router_names, args.cc_delay)
cchannels += router_cchannels
output_dict[Topology.ALL_C_CHANNEL] = cchannels

# write other config options to output dictionary
final_config(output_dict, args)

# write final json
path = os.path.join(args.directory, args.output)
output_file = open(path, 'w')
json.dump(output_dict, output_file, indent=4)
