"""Sheet 19, the VTX port: every calculated value. Plain python3: python3 calc/b19_ethernet_vtx.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eth_port  # noqa: E402

eth_port.port("Sheet 19, VTX port (ENET2, Linux fec)", "ETH2", 2, links=True)
eth_port.total()
