"""Archivos de muestra para las pruebas (solo biblioteca estandar).

python muestras.py crear CARPETA
python muestras.py comparar CARPETA RECUPERADOS [--sin-txt]
"""
import hashlib
import io
import os
import random
import struct
import sys
import wave
import zipfile
import zlib


def png(azar, n):
    filas = b"".join(b"\0" + azar.randbytes(n * 3) for _ in range(n))

    def bloque(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return (b"\x89PNG\r\n\x1a\n" + bloque(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0))
            + bloque(b"IDAT", zlib.compress(filas)) + bloque(b"IEND", b""))


def wav(azar):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(8000)
        w.writeframes(azar.randbytes(90000))
    return b.getvalue()


def comprimido(azar):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("datos.bin", azar.randbytes(150000))
    return b.getvalue()


def crear(carpeta):
    azar = random.Random(1)
    archivos = {f"Fotos del viaje/foto numero {i}.png": png(azar, 60 + i) for i in range(12)}
    archivos.update({
        "Señal ñandú.png": png(azar, 200), "audio largo.wav": wav(azar),
        "cosas.zip": comprimido(azar), "notas importantes.txt": b"texto importante\r\n" * 3000,
        "documento final.pdf": b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n" + b"% relleno\n" * 4000
                               + b"trailer\n<<>>\nstartxref\n0\n%%EOF\n"})
    for n, d in archivos.items():
        r = os.path.join(carpeta, "muestras", *n.split("/"))
        os.makedirs(os.path.dirname(r), exist_ok=True)
        with open(r, "wb") as f:
            f.write(d)
            f.flush()
            os.fsync(f.fileno())


def huellas(carpeta):
    r = {}
    for d, _, fs in os.walk(carpeta):
        for f in fs:
            with open(os.path.join(d, f), "rb") as h:
                r[hashlib.sha256(h.read()).hexdigest()] = os.path.relpath(os.path.join(d, f), carpeta)
    return r


def comparar(original, recuperados, sin_txt):
    a, b = huellas(original), huellas(recuperados)
    faltan = [n for h, n in a.items() if h not in b and not (sin_txt and n.endswith(".txt"))]
    print(ascii(f"{len(set(a) & set(b))} de {len(a)} identicos. Faltan: {faltan}"))
    sys.exit(1 if faltan or not a else 0)


def firmas(origen):
    """Cuantos PNG hay en el disco crudo y cuantos MB no estan en cero."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "recuperador"))
    import recuperar as r
    d = r.Disco(r.normalizar(origen))
    n = llenos = 0
    for p in range(0, d.tam, r.MB):
        b = d.leer_directo(p, r.MB)
        n += b.count(b"\x89PNG\r\n\x1a\n")
        llenos += any(b)
    print(f"En el disco crudo: {n} PNG, {llenos} MB con datos")


if __name__ == "__main__":
    if sys.argv[1] == "crear":
        crear(sys.argv[2])
    elif sys.argv[1] == "firmas":
        firmas(sys.argv[2])
    else:
        comparar(sys.argv[2], sys.argv[3], "--sin-txt" in sys.argv)
