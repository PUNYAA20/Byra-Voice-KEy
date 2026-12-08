"""Line-by-line port of app.js mulaw() vs audioop.lin2ulaw (reference G.711) over every int16 value."""
import audioop, struct

def js_mulaw(s):
    sign = 0x80 if s < 0 else 0
    if sign: s = -s
    if s > 32635: s = 32635
    s += 0x84
    exp, m = 7, 0x4000
    while (s & m) == 0 and exp > 0:
        exp -= 1; m >>= 1
    return ~(sign | (exp << 4) | ((s >> (exp + 3)) & 0x0F)) & 0xFF

bad = 0
for v in range(-32768, 32768):
    ref = audioop.lin2ulaw(struct.pack("<h", v), 2)[0]
    if js_mulaw(v) != ref:
        bad += 1
        if bad < 5: print("mismatch", v, js_mulaw(v), ref)
print("mismatches:", bad, "of 65536")
# decoded error for mismatches (if any) is what matters on the wire
