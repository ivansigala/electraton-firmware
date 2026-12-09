"""Sheet 19: the port of the video transmitter. The circuit is in eth_port.py and is the same as sheet 12's, with
PHY address 2 and a 0 ohm link in the reset line: its pad on the SOM is in the always-on domain, and whether Linux
can drive it while the Cortex-M33 runs has not been tried. The interrupt stays on the PHY (pull-up and test pad):
its pad went to the USB host port's VBUS enable on 2026-12-09, and Linux polls this PHY's link instead."""
from kit import block

from blocks.eth_port import eth_port

B = block(19, "Ethernet, VTX: RGMII PHY at 1.8 V on ENET2 (Linux fec), address 2, crystal, jack with magnetics")
eth_port(B, 19, "ETH2", 2, "VTX", links=True, soc_port="ENET2", int_to_som=False)
