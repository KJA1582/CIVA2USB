import struct
import sys

BASE = 0x08007000
APP_MAX = 0x19000
FAMILY = 0x647824B6

if len(sys.argv) < 3:
  sys.exit("usage: bin2uf2.py in.bin out.uf2 [base_hex]")
src, dst = sys.argv[1], sys.argv[2]
base = int(sys.argv[3], 16) if len(sys.argv) > 3 else BASE
data = open(src, "rb").read()
if len(data) > APP_MAX:
  sys.exit("image is %d bytes, limit %d" % (len(data), APP_MAX))
data += b"\xFF" * (-len(data) % 256)
n = len(data) // 256
out = bytearray()
for i in range(n):
  hdr = struct.pack("<8I", 0x0A324655, 0x9E5D5157, 0x2000, base + i * 256, 256, i, n, FAMILY)
  out += hdr + data[i * 256:(i + 1) * 256] + b"\x00" * 220 + struct.pack("<I", 0x0AB16F30)
open(dst, "wb").write(out)
print("%s: %d blocks, %d bytes" % (dst, n, len(out)))