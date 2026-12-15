"""Compress embedded PNG textures inside a GLB to 512px JPEG so single-file SolarLab-Studio.html stays compact."""
import json
import struct
import sys
from pathlib import Path
import cv2
import numpy as np


def compress_glb(src: Path, dst: Path, max_dim: int = 512, quality: int = 80):
    raw = src.read_bytes()
    magic, ver, length = struct.unpack_from('<4sII', raw, 0)
    assert magic == b'glTF' and ver == 2
    jlen, jtype = struct.unpack_from('<II', raw, 12)
    assert jtype == 0x4E4F534A
    gltf = json.loads(raw[20:20 + jlen].decode('utf-8'))
    bin_off = 20 + jlen
    blen, btype = struct.unpack_from('<II', raw, bin_off)
    assert btype == 0x004E4942
    bin_data = raw[bin_off + 8:bin_off + 8 + blen]

    img_bvs = {img['bufferView']: i for i, img in enumerate(gltf.get('images', [])) if 'bufferView' in img}
    new_chunks = bytearray()
    for idx, bv in enumerate(gltf['bufferViews']):
        off = bv.get('byteOffset', 0)
        sz = bv['byteLength']
        chunk = bin_data[off:off + sz]
        if idx in img_bvs:
            im = cv2.imdecode(np.frombuffer(chunk, np.uint8), cv2.IMREAD_COLOR)
            if im is not None:
                h, w = im.shape[:2]
                if max(h, w) > max_dim:
                    s = max_dim / max(h, w)
                    im = cv2.resize(im, (int(round(w * s)), int(round(h * s))), interpolation=cv2.INTER_AREA)
                ok, enc = cv2.imencode('.jpg', im, [cv2.IMWRITE_JPEG_QUALITY, quality])
                if ok:
                    chunk = enc.tobytes()
                    gltf['images'][img_bvs[idx]]['mimeType'] = 'image/jpeg'
        # 4-byte align
        while len(new_chunks) % 4:
            new_chunks.append(0)
        bv['byteOffset'] = len(new_chunks)
        bv['byteLength'] = len(chunk)
        new_chunks.extend(chunk)
    while len(new_chunks) % 4:
        new_chunks.append(0)
    gltf['buffers'][0]['byteLength'] = len(new_chunks)

    jbytes = json.dumps(gltf, separators=(',', ':')).encode('utf-8')
    while len(jbytes) % 4:
        jbytes += b' '
    total = 12 + 8 + len(jbytes) + 8 + len(new_chunks)
    out = bytearray()
    out.extend(struct.pack('<4sII', b'glTF', 2, total))
    out.extend(struct.pack('<II', len(jbytes), 0x4E4F534A))
    out.extend(jbytes)
    out.extend(struct.pack('<II', len(new_chunks), 0x004E4942))
    out.extend(new_chunks)
    dst.write_bytes(bytes(out))
    print(f'COMPRESSED_GLB {src} ({len(raw)/1e6:.2f} MB) -> {dst} ({len(out)/1e6:.2f} MB)')


if __name__ == '__main__':
    compress_glb(Path(sys.argv[1]), Path(sys.argv[2]))
