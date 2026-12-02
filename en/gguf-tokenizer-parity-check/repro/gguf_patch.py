#!/usr/bin/env python3
"""Copy a vocab-only GGUF (no tensors) while changing header keys. Used to inject one fault at a time.

  gguf_patch.py in.gguf out.gguf [--set KEY=str:VALUE | KEY=bool:true | KEY=u32:N] [--remove KEY]
                                 [--token-type ID=N] [--token-text ID=TEXT]
"""
import struct, sys

SC = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 6: "<f", 7: "<?", 10: "<Q", 11: "<q", 12: "<d"}


def parse(buf):
    pos = 4
    version, n_tensors, n_kv = struct.unpack_from("<IQQ", buf, pos); pos += 20
    assert buf[:4] == b"GGUF" and n_tensors == 0, "vocab-only GGUF expected"

    def rstr():
        nonlocal pos
        n, = struct.unpack_from("<Q", buf, pos); pos += 8
        s = buf[pos:pos + n]; pos += n
        return s

    def rval(t):
        nonlocal pos
        if t in SC:
            v, = struct.unpack_from(SC[t], buf, pos); pos += struct.calcsize(SC[t]); return v
        if t == 8:
            return rstr()
        et, n = struct.unpack_from("<IQ", buf, pos); pos += 12
        return (et, [rval(et) for _ in range(n)])
    kv = []
    for _ in range(n_kv):
        k = rstr().decode(); t, = struct.unpack_from("<I", buf, pos); pos += 4
        kv.append([k, t, rval(t)])
    return version, kv


def wstr(b):
    return struct.pack("<Q", len(b)) + b


def wval(t, v):
    if t in SC:
        return struct.pack(SC[t], v)
    if t == 8:
        return wstr(v)
    et, items = v
    return struct.pack("<IQ", et, len(items)) + b"".join(wval(et, x) for x in items)


def main(argv):
    src, dst, ops = argv[1], argv[2], argv[3:]
    version, kv = parse(open(src, "rb").read())
    d = {k: i for i, (k, _, _) in enumerate(kv)}
    i = 0
    while i < len(ops):
        op, arg = ops[i], ops[i + 1]; i += 2
        if op == "--remove":
            kv = [e for e in kv if e[0] != arg]; d = {k: j for j, (k, _, _) in enumerate(kv)}
        elif op == "--set":
            k, rest = arg.split("=", 1); ty, val = rest.split(":", 1)
            e = [k, 8, val.encode()] if ty == "str" else [k, 7, val == "true"] if ty == "bool" else [k, 4, int(val)]
            if k in d: kv[d[k]] = e
            else: kv.append(e); d[k] = len(kv) - 1
        elif op == "--token-type":
            a, b = arg.split("="); kv[d["tokenizer.ggml.token_type"]][2][1][int(a)] = int(b)
        elif op == "--token-text":
            a, b = arg.split("=", 1); kv[d["tokenizer.ggml.tokens"]][2][1][int(a)] = b.encode()
        else:
            raise SystemExit("unknown option " + op)
    out = b"GGUF" + struct.pack("<IQQ", version, 0, len(kv))
    for k, t, v in kv:
        out += wstr(k.encode()) + struct.pack("<I", t) + wval(t, v)
    open(dst, "wb").write(out)


if __name__ == "__main__":
    main(sys.argv)
