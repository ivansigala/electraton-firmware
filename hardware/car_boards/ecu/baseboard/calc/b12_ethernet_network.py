"""Sheet 12, the network port: every calculated value. Plain python3: python3 calc/b12_ethernet_network.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eth_port  # noqa: E402

eth_port.port("Sheet 12, network port (ENET1, Linux eqos)", "ETH", 1, links=False)
eth_port.total()
