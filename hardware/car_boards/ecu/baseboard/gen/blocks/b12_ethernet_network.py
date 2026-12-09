"""Sheet 12: the network port. The circuit is in eth_port.py and is the same as sheet 19's."""
from kit import block

from blocks.eth_port import eth_port

B = block(12, "Ethernet, network: RGMII PHY at 1.8 V on ENET1 (Linux eqos), address 1, crystal, jack with magnetics")
eth_port(B, 12, "ETH", 1, "NETWORK", links=False, soc_port="ENET1")
