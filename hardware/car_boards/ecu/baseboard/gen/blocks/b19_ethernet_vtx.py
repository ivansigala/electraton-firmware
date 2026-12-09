"""Sheet 19: the port of the video transmitter. The circuit is in eth_port.py and is the same as sheet 12's, with
PHY address 2 and with 0 ohm links in the reset and interrupt lines: the two pads they use on the SOM are in the
always-on domain, and whether Linux can drive them while the Cortex-M33 runs has not been tried."""
from kit import block

from blocks.eth_port import eth_port

B = block(19, "Ethernet, VTX: RGMII PHY at 1.8 V on ENET2 (Linux fec), address 2, crystal, jack with magnetics")
eth_port(B, 19, "ETH2", 2, "VTX", links=True, soc_port="ENET2")
