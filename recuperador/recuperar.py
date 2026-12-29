#!/usr/bin/env python3
"""cor.aye - Recuperador de archivos para pendrives y tarjetas de memoria.

Solo LEE el pendrive; lo recuperado se guarda en otra carpeta.
No necesita instalar nada aparte de Python 3.8 o superior.

Uso normal:      python recuperar.py            (menu interactivo)
Uso avanzado:    python recuperar.py ORIGEN DESTINO [--todo]
ORIGEN: letra (E:), dispositivo (/dev/sdb1) o archivo de imagen (.img)
"""
import argparse
import csv
import datetime
import os
import re
import stat
import struct
import sys
from array import array

MB = 1024 * 1024
SECTOR = 512
ALIGN = 4096


# ---------------------------------------------------------------- lectura

class Disco:
    """Lectura alineada y de solo lectura; los sectores rotos se leen como ceros."""

    def __init__(self, ruta):
        self.errores = 0
        self.f = open(ruta, "rb", buffering=0)
        self.tam = self._tamano()
        if self.tam <= 0:
            raise OSError("no se pudo determinar el tamano del dispositivo")
        self._pos = -1
        self._bloque = b""

    def _tamano(self):
        if os.name == "nt" and not stat.S_ISREG(_modo(self.f)):
            import ctypes
            import msvcrt
            from ctypes import wintypes
            ctl = ctypes.WinDLL("kernel32", use_last_error=True).DeviceIoControl
            ctl.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID,
                            wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                            ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
            largo, n = ctypes.c_longlong(0), wintypes.DWORD(0)
            # IOCTL_DISK_GET_LENGTH_INFO
            if not ctl(msvcrt.get_osfhandle(self.f.fileno()), 0x7405C, None, 0,
                       ctypes.byref(largo), 8, ctypes.byref(n), None):
                raise ctypes.WinError(ctypes.get_last_error())
            return largo.value
        if sys.platform == "darwin" and not stat.S_ISREG(_modo(self.f)):
            import fcntl
            bs = struct.unpack("I", fcntl.ioctl(self.f, 0x40046418, b"\0" * 4))[0]
            bc = struct.unpack("Q", fcntl.ioctl(self.f, 0x40086419, b"\0" * 8))[0]
            return bs * bc
        return self.f.seek(0, 2)

    def _crudo(self, pos, n):
        """pos y n alineados. Si falla, reintenta por partes."""
        try:
            self.f.seek(pos)
            partes, falta = [], n
            while falta:
                d = self.f.read(falta)
                if not d:
                    break
                partes.append(d)
                falta -= len(d)
            return b"".join(partes) + b"\0" * falta
        except OSError:
            if n <= ALIGN:
                self.errores += 1
                return b"\0" * n
            paso = max(ALIGN, n // 16 // ALIGN * ALIGN)
            return b"".join(self._crudo(p, min(paso, pos + n - p))
                            for p in range(pos, pos + n, paso))

    def leer_directo(self, pos, n):
        if pos < 0 or pos >= self.tam or n <= 0:
            return b""
        n = min(n, self.tam - pos)
        ini = pos // ALIGN * ALIGN
        fin = min(self.tam, (pos + n + ALIGN - 1) // ALIGN * ALIGN)
        return self._crudo(ini, fin - ini)[pos - ini:pos - ini + n]

    def leer(self, pos, n):
        """Lecturas chicas con cache de 1 MB."""
        if pos // MB != (pos + max(n, 1) - 1) // MB:
            return self.leer_directo(pos, n)
        b = pos // MB * MB
        if b != self._pos:
            self._bloque, self._pos = self.leer_directo(b, MB), b
        return self._bloque[pos - b:pos - b + n]


def _modo(f):
    try:
        return os.fstat(f.fileno()).st_mode
    except OSError:      # Windows no siempre permite fstat en un volumen
        return 0


def u16(b, o):
    return struct.unpack_from("<H", b, o)[0]


def u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def u64(b, o):
    return struct.unpack_from("<Q", b, o)[0]


# ------------------------------------------- sistemas de archivos FAT/exFAT

class Borrado:
    def __init__(self, ruta, tam, cluster, contiguo=True):
        self.ruta, self.tam, self.cluster = ruta, tam, cluster
        self.contiguo = contiguo


class SistemaBase:
    """clusters numerados desde 2; self.datos = posicion del cluster 2."""

    def pos(self, c):
        return self.datos + (c - 2) * self.tc

    def valido(self, c):
        return 2 <= c < self.n + 2

    def en_uso_pos(self, pos):
        c = (pos - self.datos) // self.tc + 2
        return self.valido(c) and self.usado(c)

    def cadena(self, c):
        vistos, r = set(), []
        while self.valido(c) and c not in vistos:
            vistos.add(c)
            r.append(c)
            c = self.fat[c] & self.mascara if c < len(self.fat) else 0
        return r

    def libres_desde(self, c, cuantos):
        """Primer cluster y luego los siguientes que esten libres."""
        r = [c]
        c += 1
        while len(r) < cuantos and self.valido(c):
            if not self.usado(c):
                r.append(c)
            c += 1
        return r

    def clusters_de(self, b):
        cuantos = (b.tam + self.tc - 1) // self.tc
        if not b.contiguo:                      # exFAT conserva la cadena
            r = self.cadena(b.cluster)
            if len(r) == cuantos:
                return r
        return self.libres_desde(b.cluster, cuantos)

    def leer_dir(self, c, borrado):
        if not borrado:
            return b"".join(self.d.leer(self.pos(x), self.tc) for x in self.cadena(c))
        datos = self.d.leer(self.pos(c), self.tc)
        for x in self.libres_desde(c, 257)[1:]:
            if datos[-32] == 0:                 # el directorio ya termino
                break
            mas = self.d.leer(self.pos(x), self.tc)
            if not self.parece_dir(mas):
                break
            datos += mas
        return datos

    def borrados(self):
        res, vistos = [], set()
        pila = [("", self.raiz(), False)]
        while pila:
            ruta, datos, dir_borrado = pila.pop()
            for nombre, es_dir, tam, c, borrado, contiguo in self.entradas(datos):
                borrado = borrado or dir_borrado
                completa = ruta + "/" + nombre if ruta else nombre
                if not self.valido(c):
                    continue
                if es_dir:
                    if (c in vistos or completa.count("/") > 40
                            or (borrado and self.usado(c))):
                        continue
                    if borrado and not self.dir_borrado_ok(c):
                        continue
                    vistos.add(c)
                    if borrado or not contiguo or self.mascara == 0x0FFFFFFF \
                            or self.mascara == 0xFFFF:
                        d = self.leer_dir(c, borrado)
                    else:                       # exFAT sin cadena FAT
                        d = self.d.leer_directo(self.pos(c), min(tam, 256 * MB))
                    pila.append((completa, d, borrado))
                elif borrado and 0 < tam <= self.n * self.tc:
                    res.append(Borrado(completa, tam, c, contiguo))
        return res


class FAT(SistemaBase):
    def __init__(self, d, base, b):
        self.d = d
        bps, spc = u16(b, 11), b[13]
        if bps not in (512, 1024, 2048, 4096) or spc == 0 or spc & (spc - 1):
            raise ValueError
        res, nf, ents = u16(b, 14), b[16], u16(b, 17)
        tot = u16(b, 19) or u32(b, 32)
        tf = u16(b, 22) or u32(b, 36)
        if not res or nf not in (1, 2) or not tf or not tot:
            raise ValueError
        self.tc = bps * spc
        self.pos_raiz = base + (res + nf * tf) * bps
        self.tam_raiz = ents * 32
        sr = (self.tam_raiz + bps - 1) // bps
        self.datos = self.pos_raiz + sr * bps
        self.n = (tot - res - nf * tf - sr) // spc
        if self.n < 4085:
            raise ValueError                    # FAT12: diskettes
        self.es32 = ents == 0
        self.nombre = "FAT32" if self.es32 else "FAT16"
        self.mascara = 0x0FFFFFFF if self.es32 else 0xFFFF
        self.fat = _tabla(d.leer_directo(base + res * bps,
                          min(tf * bps, (self.n + 2) * (4 if self.es32 else 2))),
                          "I" if self.es32 else "H")
        self.c_raiz = u32(b, 44)

    def usado(self, c):
        return c < len(self.fat) and self.fat[c] & self.mascara != 0

    def raiz(self):
        if self.es32:
            return self.leer_dir(self.c_raiz, False)
        return self.d.leer_directo(self.pos_raiz, self.tam_raiz)

    def dir_borrado_ok(self, c):
        return self.d.leer(self.pos(c), 11) == b".          "

    def parece_dir(self, b):
        alguno = False
        for o in range(0, len(b), 32):
            e = b[o:o + 32]
            if e[0] == 0:
                break
            if e[11] != 0x0F and (e[11] & 0xC0 or any(x < 0x20 for x in e[1:11])):
                return False
            alguno = True
        return alguno

    def entradas(self, b):
        largo, chk = [], None
        for o in range(0, len(b) - 31, 32):
            e = b[o:o + 32]
            if e[0] == 0:
                break
            if e[11] & 0x3F == 0x0F:
                if chk != (e[13], e[0] == 0xE5):
                    largo, chk = [], (e[13], e[0] == 0xE5)
                largo.insert(0, e[1:11] + e[14:26] + e[28:32])
                continue
            borrado = e[0] == 0xE5
            partes = largo if chk and chk[1] == borrado else []
            largo, chk = [], None
            if e[11] & 0x08 or e[0] == 0x2E:
                continue
            if partes:
                nombre = b"".join(partes).decode("utf-16-le", "replace").split("\0")[0]
            else:
                p = (b"_" if borrado else e[:1]) + e[1:8]
                nombre = p.decode("cp850").rstrip()
                ext = e[8:11].decode("cp850").rstrip()
                nombre += "." + ext if ext else ""
            c = u16(e, 26) | (u16(e, 20) << 16 if self.es32 else 0)
            es_dir, tam = bool(e[11] & 0x10), u32(e, 28)
            if borrado and self.es32 and u16(e, 20) == 0:
                c = self._corregir(c, es_dir, nombre)
            yield nombre, es_dir, tam, c, borrado, True

    def _corregir(self, bajo, es_dir, nombre):
        """Windows a veces borra los 16 bits altos del cluster inicial.
        Se prueban las alternativas hasta que el contenido coincida."""
        def ok(c):
            if not self.valido(c) or self.usado(c):
                return False
            if es_dir:
                return (self.dir_borrado_ok(c)
                        and u16(self.d.leer(self.pos(c), 32), 26) == bajo)
            return coincide(nombre, self.d.leer(self.pos(c), 16)) is True
        if not es_dir and coincide(nombre, b"") is None:
            return bajo
        for alto in range((self.n + 1 >> 16) + 1):
            if ok(bajo | alto << 16):
                return bajo | alto << 16
        return bajo


class ExFAT(SistemaBase):
    nombre = "exFAT"
    mascara = 0xFFFFFFFF

    def __init__(self, d, base, b):
        self.d = d
        bs, cs = b[108], b[109]
        if not 9 <= bs <= 12 or bs + cs > 25:
            raise ValueError
        self.tc = 1 << (bs + cs)
        self.n = u32(b, 92)
        self.datos = base + (u32(b, 88) << bs)
        self.fat = _tabla(d.leer_directo(base + (u32(b, 80) << bs),
                          min(u32(b, 84) << bs, (self.n + 2) * 4)), "I")
        self.c_raiz = u32(b, 96)
        self.mapa = b""
        r = self.raiz()
        for o in range(0, len(r) - 31, 32):
            if r[o] == 0x81:
                self.mapa = d.leer_directo(self.pos(u32(r, o + 20)), u64(r, o + 24))
                break
        if not self.mapa:
            raise ValueError

    def usado(self, c):
        i = c - 2
        return i >> 3 < len(self.mapa) and bool(self.mapa[i >> 3] >> (i & 7) & 1)

    def raiz(self):
        return self.leer_dir(self.c_raiz, False)

    def dir_borrado_ok(self, c):
        return self.parece_dir(self.d.leer(self.pos(c), self.tc))

    def parece_dir(self, b):
        return b[0] in (0x05, 0x85) and len(b) > 64 and b[32] in (0x40, 0xC0)

    def entradas(self, b):
        o = 0
        while o + 96 <= len(b):
            t = b[o]
            if t == 0:
                break
            if t & 0x7F != 0x05 or b[o + 32] & 0x7F != 0x40:
                o += 32
                continue
            s = b[o + 32:o + 64]
            nombre = b""
            for k in range(2, b[o + 1] + 1):
                e = b[o + 32 * k:o + 32 * k + 32]
                if len(e) < 32 or e[0] & 0x7F != 0x41:
                    break
                nombre += e[2:]
            nombre = nombre[:s[3] * 2].decode("utf-16-le", "replace")
            if nombre:
                yield (nombre, bool(u16(b, o + 4) & 0x10), u64(s, 24), u32(s, 20),
                       not t & 0x80, bool(s[1] & 2))
                o += 32 * (b[o + 1] + 1)
            else:
                o += 32


def _tabla(b, tipo):
    a = array(tipo)
    a.frombytes(b[:len(b) // a.itemsize * a.itemsize])
    if sys.byteorder == "big":
        a.byteswap()
    return a


def abrir_sistema(d):
    b = d.leer(0, 512)
    bases = [0]
    if len(b) == 512 and b[510:] == b"\x55\xaa":
        bases += [u32(b, 446 + 16 * i + 8) * SECTOR for i in range(4)
                  if b[446 + 16 * i + 4]]
    for base in bases:
        b = d.leer(base, 512)
        if len(b) < 512 or b[510:] != b"\x55\xaa":
            continue
        try:
            return ExFAT(d, base, b) if b[3:11] == b"EXFAT   " else FAT(d, base, b)
        except (ValueError, struct.error, IndexError):
            continue
    return None


# ------------------------------------------------------ firmas de archivos

FIRMAS = {
    "jpg jpeg": [b"\xff\xd8\xff"], "png": [b"\x89PNG"], "gif": [b"GIF8"],
    "pdf": [b"%PDF"], "zip docx xlsx pptx odt ods odp epub apk jar": [b"PK"],
    "doc xls ppt msi": [b"\xd0\xcf\x11\xe0"], "7z": [b"7z\xbc\xaf"],
    "rar": [b"Rar!"], "wav avi webp": [b"RIFF"], "mp3": [b"ID3", b"\xff\xfb",
    b"\xff\xf3", b"\xff\xfa"], "mkv webm": [b"\x1aE\xdf\xa3"], "bmp": [b"BM"],
    "exe dll": [b"MZ"],
}
FIRMA_DE = {e: f for k, f in FIRMAS.items() for e in k.split()}


def coincide(nombre, b):
    """True/False si el contenido corresponde a la extension; None si no se sabe."""
    ext = nombre.rsplit(".", 1)[-1].lower() if "." in nombre else ""
    if ext in ("mp4", "m4a", "m4v", "heic", "3gp"):
        return b[4:8] == b"ftyp"
    if ext not in FIRMA_DE:
        return None
    return any(b.startswith(f) for f in FIRMA_DE[ext])


def buscar(d, patron, pos, limite):
    """Primera aparicion de la regex desde pos (devuelve posicion o -1)."""
    limite = min(limite, d.tam)
    while pos < limite:
        n = min(MB - pos % MB, limite - pos)
        m = patron.search(d.leer(pos, n) + d.leer(pos + n, 15))
        if m:
            return pos + m.start()
        pos += n
    return -1


MARCADOR = re.compile(rb"\xff[^\x00\xff\xd0-\xd7]", re.S)


def tam_jpg(d, p):
    q, lim, sos = p + 2, p + 80 * MB, False
    while q < lim:
        h = d.leer(q, 4)
        if len(h) < 2 or h[0] != 0xFF:
            return None
        if h[1] == 0xFF:
            q += 1
            continue
        if h[1] == 0xD9:
            return (q + 2 - p, "jpg") if sos else None
        if len(h) < 4 or h[1] < 0xC0 or 0xD0 <= h[1] <= 0xD8:
            return None
        q += 2 + struct.unpack(">H", h[2:])[0]
        if h[1] == 0xDA:
            sos = True
            q = buscar(d, MARCADOR, q, lim)
            if q < 0:
                return None
    return None


def tam_png(d, p):
    q = p + 8
    while q < p + 500 * MB:
        h = d.leer(q, 8)
        if len(h) < 8 or not h[4:].isalpha():
            return None
        q += 12 + struct.unpack(">I", h[:4])[0]
        if h[4:] == b"IEND":
            return q - p, "png"
    return None


def tam_gif(d, p):
    h = d.leer(p, 13)
    if len(h) < 13:
        return None
    q = p + 13 + (3 << (h[10] & 7) + 1 if h[10] & 0x80 else 0)
    while q < p + 200 * MB:
        t = d.leer(q, 10)
        if not t:
            return None
        if t[0] == 0x3B:
            return q + 1 - p, "gif"
        if t[0] == 0x21:
            q += 2
        elif t[0] == 0x2C and len(t) == 10:
            q += 11 + (3 << (t[9] & 7) + 1 if t[9] & 0x80 else 0)
        else:
            return None
        while True:
            n = d.leer(q, 1)
            if not n:
                return None
            q += 1 + n[0]
            if n[0] == 0:
                break
    return None


EOF_PDF = re.compile(rb"%%EOF")


def tam_pdf(d, p):
    q, fin = p, None
    while True:
        q = buscar(d, EOF_PDF, q, p + 200 * MB)
        if q < 0:
            break
        q += 5
        cola = d.leer(q, 64)
        fin = q + min(2, len(cola) - len(cola.lstrip(b"\r\n")))
        # Un PDF puede tener varios %%EOF: sigue si continuan mas objetos
        if not re.match(rb"\s*(\d+ \d+ obj|xref|%)", cola):
            break
    return (fin - p, "pdf") if fin else None


class IndiceZip:
    """Finales de ZIP ya vistos, para no releer lo mismo por cada candidato."""
    PAT = re.compile(rb"PK\x05\x06")

    def __init__(self):
        self.finales, self.hasta = [], 0

    def tam(self, d, p):
        self.finales = [e for e in self.finales if e > p]
        self.hasta = max(self.hasta, p)
        i, lim = 0, p + 500 * MB
        while True:
            while i < len(self.finales):
                e = self.finales[i]
                i += 1
                h = d.leer(e, 22)
                if len(h) == 22 and p + u32(h, 16) + u32(h, 12) == e:
                    ini = p + u32(h, 16)
                    if d.leer(ini, 4) == b"PK\x01\x02":
                        cd = d.leer(ini, min(u32(h, 12), MB))
                        return e + 22 + u16(h, 20) - p, self.tipo(d, p, cd)
            if self.hasta >= min(lim, d.tam):
                return None
            e = buscar(d, self.PAT, self.hasta, lim)
            self.hasta = e + 4 if e >= 0 else min(lim, d.tam)
            if e >= 0:
                self.finales.append(e)

    @staticmethod
    def tipo(d, p, cd):
        m = re.search(rb"mimetypeapplication/(epub|vnd\.oasis\.opendocument\.(\w+))",
                      d.leer(p, 128))
        if m:
            return {b"text": "odt", b"spreadsheet": "ods",
                    b"presentation": "odp"}.get(m.group(2), "epub")
        for clave, ext in ((b"word/", "docx"), (b"xl/", "xlsx"), (b"ppt/", "pptx"),
                           (b"AndroidManifest.xml", "apk")):
            if clave in cd:
                return ext
        return "zip"


CAJAS = {b"ftyp", b"moov", b"mdat", b"free", b"skip", b"wide", b"meta", b"uuid",
         b"moof", b"mfra", b"sidx", b"styp", b"udta", b"pnot", b"PICT", b"beam"}


def tam_mp4(d, p):
    q, vistas = p, set()
    while q < d.tam:
        h = d.leer(q, 16)
        if len(h) < 16 or h[4:8] not in CAJAS or (h[4:8] == b"ftyp" and q != p):
            break
        n = struct.unpack(">I", h[:4])[0]
        if n == 1:
            n = struct.unpack(">Q", h[8:])[0]
        if n < 8 or q + n > d.tam:
            break
        vistas.add(h[4:8])
        q += n
    if b"mdat" not in vistas or not vistas & {b"moov", b"meta", b"moof"}:
        return None
    marca = d.leer(p + 8, 4)
    ext = ("mov" if marca == b"qt  " else "m4a" if marca[:3] == b"M4A"
           else "3gp" if marca[:2] == b"3g"
           else "heic" if marca in (b"heic", b"heix", b"mif1") else "mp4")
    return q - p, ext


def tam_riff(d, p):
    h = d.leer(p, 12)
    ext = {b"WAVE": "wav", b"AVI ": "avi", b"WEBP": "webp"}.get(h[8:12])
    if not ext or u32(h, 4) < 12:
        return None
    fin = p + 8 + u32(h, 4)
    fin += fin - p & 1
    while ext == "avi":                         # AVI de mas de 1 GB
        h = d.leer(fin, 12)
        if h[:4] != b"RIFF" or h[8:12] != b"AVIX":
            break
        fin += 8 + u32(h, 4)
    return fin - p, ext


def tam_7z(d, p):
    h = d.leer(p, 32)
    if len(h) < 32 or not u64(h, 20):
        return None
    return 32 + u64(h, 12) + u64(h, 20), "7z"


KBPS1 = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320]
KBPS2 = [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160]


def tam_mp3(d, p):
    h = d.leer(p, 10)
    if len(h) < 10 or h[3] > 4 or any(x & 0x80 for x in h[6:]):
        return None
    q = p + 10 + (h[6] << 21 | h[7] << 14 | h[8] << 7 | h[9])
    # algunos programas dejan relleno de ceros tras la etiqueta
    salto = d.leer(q, 4096)
    q += len(salto) - len(salto.lstrip(b"\0"))
    cuadros = 0
    while True:
        h = d.leer(q, 4)
        if len(h) < 4 or h[0] != 0xFF or h[1] & 0xE6 != 0xE2:
            break
        v, br, sr = h[1] >> 3 & 3, h[2] >> 4, h[2] >> 2 & 3
        if v == 1 or br in (0, 15) or sr == 3:
            break
        hz = (44100, 48000, 32000)[sr] >> {3: 0, 2: 1, 0: 2}[v]
        q += (144000 * KBPS1[br] if v == 3 else 72000 * KBPS2[br]) // hz + (h[2] >> 1 & 1)
        cuadros += 1
    if cuadros < 20:
        return None
    if d.leer(q, 3) == b"TAG":
        q += 128
    return q - p, "mp3"


def tam_ole(d, p):
    h = d.leer(p, 512)
    if len(h) < 512 or u16(h, 30) not in (9, 12):
        return None
    ts = 1 << u16(h, 30)
    nfat, ultimo = u32(h, 44), -1
    if not 1 <= nfat <= 109:                    # hasta ~7 MB (o 436 MB en v4)
        return None
    for i in range(nfat):
        s = u32(h, 76 + 4 * i)
        t = _tabla(d.leer(p + (s + 1) * ts, ts), "I")
        if len(t) < ts // 4:
            return None
        for j, x in enumerate(t):
            if x != 0xFFFFFFFF:
                ultimo = i * (ts // 4) + j
    if ultimo < 0:
        return None
    tam = (ultimo + 2) * ts
    dirs = d.leer(p + (u32(h, 48) + 1) * ts, 4096)
    for nombre, ext in (("WordDocument", "doc"), ("Workbook", "xls"), ("Book", "xls"),
                        ("PowerPoint Document", "ppt")):
        if nombre.encode("utf-16-le") in dirs:
            return tam, ext
    return tam, "ole"


INICIO = re.compile(
    rb"\xff\xd8\xff|\x89PNG\r\n\x1a\n|GIF8[79]a|%PDF-|PK\x03\x04|ftyp|RIFF|"
    rb"7z\xbc\xaf\x27\x1c|ID3[\x02-\x04]|\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")


def medir(d, p, firma, zips):
    try:
        if firma == b"PK\x03\x04":
            return zips.tam(d, p)
        for ini, f in ((b"\xff\xd8", tam_jpg), (b"\x89P", tam_png), (b"GI", tam_gif),
                       (b"%P", tam_pdf), (b"ft", tam_mp4), (b"RI", tam_riff),
                       (b"7z", tam_7z), (b"ID", tam_mp3), (b"\xd0", tam_ole)):
            if firma.startswith(ini):
                return f(d, p)
    except (struct.error, IndexError):
        pass
    return None


def rastrear(d, saltar, progreso):
    """Busca archivos por contenido. Los archivos empiezan en limite de sector."""
    zips, minimo, paso = IndiceZip(), 0, 8 * MB
    for base in range(0, d.tam, paso):
        progreso(base)
        if base + paso <= minimo:
            continue
        b = d.leer_directo(base, paso)
        for m in INICIO.finditer(b):
            p = base + m.start() - (4 if m.group() == b"ftyp" else 0)
            if p % SECTOR or p < minimo or saltar(p):
                continue
            r = medir(d, p, m.group(), zips)
            if r and 64 < r[0] <= d.tam - p:
                minimo = p + r[0]
                yield p, r[0], r[1]


# ---------------------------------------------------------------- guardado

RESERVADOS = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?$", re.I)


def ruta_segura(destino, ruta):
    partes = []
    for x in ruta.split("/"):
        x = re.sub(r'[\x00-\x1f<>:"/\\|?*\ud800-\udfff]', "_", x)[-120:].strip().rstrip(". ")
        partes.append("_" + x if not x or RESERVADOS.match(x) else x)
    completa = os.path.join(destino, *partes)
    base, ext = os.path.splitext(completa)
    i = 1
    while os.path.exists(completa):
        completa, i = f"{base} ({i}){ext}", i + 1
    os.makedirs(os.path.dirname(completa), exist_ok=True)
    return completa


def guardar(d, ruta, tramos):
    with open(ruta, "wb") as f:
        for pos, n in tramos:
            while n:
                b = d.leer_directo(pos, min(n, 4 * MB))
                if not b:
                    return
                f.write(b)
                pos, n = pos + len(b), n - len(b)


def tramos_de(fs, clusters, tam):
    r = []
    for c in clusters:
        n = min(fs.tc, tam)
        if r and r[-1][0] + r[-1][1] == fs.pos(c):
            r[-1][1] += n
        else:
            r.append([fs.pos(c), n])
        tam -= n
    return r


def humano(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
        n /= 1024


def recuperar(origen, destino, todo=False):
    d = Disco(origen)
    print(f"\nTamano del pendrive: {humano(d.tam)}")
    fs = abrir_sistema(d)
    if fs:
        print(f"Formato detectado: {fs.nombre}")
    else:
        print("No se reconoce FAT ni exFAT (puede ser NTFS o estar danado): "
              "se busca solo por contenido,\ny pueden aparecer tambien "
              "archivos que no estaban borrados.")
    os.makedirs(destino, exist_ok=True)
    conteo = {"ok": 0, "dudoso": 0, "contenido": 0}
    hechos, dudosos = set(), []
    with open(os.path.join(destino, "informe.csv"), "w", newline="",
              encoding="utf-8-sig") as fi:
        inf = csv.writer(fi, delimiter=";")
        inf.writerow(["archivo", "bytes", "estado"])

        if fs:
            print("\nPaso 1: archivos borrados que conservan su nombre...")
            try:
                lista = fs.borrados()
            except (struct.error, IndexError):
                lista = []
                print("  La tabla de archivos esta danada; se sigue por contenido.")
            for b in lista:
                cl = fs.clusters_de(b)
                tramos = tramos_de(fs, cl, b.tam)
                pisado = any(fs.usado(c) for c in cl)
                cuadra = coincide(b.ruta, d.leer(fs.pos(b.cluster), 16))
                bien = (not pisado and cuadra is not False
                        and len(cl) * fs.tc >= b.tam)
                if not bien:
                    dudosos.append((b, tramos))
                    continue
                r = ruta_segura(os.path.join(destino, "con_nombre"), b.ruta)
                guardar(d, r, tramos)
                hechos.add(fs.pos(b.cluster))
                conteo["ok"] += 1
                inf.writerow([os.path.relpath(r, destino), b.tam, "con nombre"])
                print("  +", b.ruta.encode("ascii", "replace").decode())
            for b, tramos in dudosos:
                r = ruta_segura(os.path.join(destino, "dudosos"), b.ruta)
                guardar(d, r, tramos)
                conteo["dudoso"] += 1
                inf.writerow([os.path.relpath(r, destino), b.tam,
                              "probablemente sobrescrito"])

        print("\nPaso 2: busqueda por contenido (puede tardar)...")

        def saltar(p):
            return p in hechos or (fs is not None and not todo and fs.en_uso_pos(p))

        def progreso(p):
            print(f"\r  {p * 100 // d.tam:3d}%  encontrados: {conteo['contenido']}   ",
                  end="", flush=True)

        for p, tam, ext in rastrear(d, saltar, progreso):
            conteo["contenido"] += 1
            r = ruta_segura(os.path.join(destino, "por_contenido", ext),
                            f"archivo_{conteo['contenido']:05d}.{ext}")
            guardar(d, r, [(p, tam)])
            inf.writerow([os.path.relpath(r, destino), tam, "por contenido"])
        print(f"\r  100%  encontrados: {conteo['contenido']}   ")

    print("\n================ RESULTADO ================")
    print(f"  Con su nombre original : {conteo['ok']}")
    print(f"  Por contenido          : {conteo['contenido']}")
    print(f"  Dudosos                : {conteo['dudoso']}")
    if d.errores:
        print(f"  Zonas ilegibles        : {d.errores} (el pendrive esta fallando)")
    print(f"  Guardado en: {destino}")
    if not todo and conteo["ok"] + conteo["contenido"] == 0:
        print("\nNo aparecio nada recuperable en el espacio libre. Proba de nuevo con la "
              "opcion 2,\nque revisa el pendrive entero.")
    return conteo


# ------------------------------------------------------------------- menu

def unidades_windows():
    import ctypes
    k = ctypes.windll.kernel32
    res = []
    for i in range(26):
        if k.GetLogicalDrives() >> i & 1:
            letra = chr(65 + i) + ":"
            if k.GetDriveTypeW(letra + "\\") == 2:
                res.append(letra)
    return res


def normalizar(origen):
    if os.name == "nt" and re.fullmatch(r"[A-Za-z]:?\\?", origen):
        return "\\\\.\\" + origen[0].upper() + ":"
    if sys.platform == "darwin" and origen.startswith("/dev/disk"):
        return origen.replace("/dev/disk", "/dev/rdisk", 1)
    return origen


def mismo_disco(origen, destino):
    """True si destino esta dentro del dispositivo que se quiere recuperar."""
    destino = os.path.realpath(destino)
    if os.name == "nt":
        return (origen.startswith("\\\\.\\")
                and os.path.splitdrive(destino)[0].upper() == origen[4:].upper())
    while not os.path.exists(destino):
        destino = os.path.dirname(destino)
    s = os.stat(origen)
    if sys.platform == "darwin":
        import subprocess
        disco = re.match(r"/dev/r?(disk\d+)", origen)
        df = subprocess.run(["df", destino], capture_output=True, text=True).stdout
        return bool(disco and re.search(rf"/dev/{disco.group(1)}(s|\s)", df))
    if not stat.S_ISBLK(s.st_mode):
        return False
    dev = os.stat(destino).st_dev

    def sysfs(n):
        return os.path.realpath(f"/sys/dev/block/{os.major(n)}:{os.minor(n)}") + "/"
    return dev == s.st_rdev or sysfs(dev).startswith(sysfs(s.st_rdev))


def carpeta_usuario():
    """Con sudo en Linux, "~" seria la carpeta de root y no la de la persona."""
    quien = os.environ.get("SUDO_USER")
    casa = os.path.expanduser("~" + quien) if quien else ""
    return casa if os.path.isdir(casa) else os.path.expanduser("~")


def devolver_duenio(destino):
    """Con sudo, lo recuperado quedaria a nombre de root."""
    try:
        uid, gid = int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"])
        for raiz, _, archivos in os.walk(destino):
            os.chown(raiz, uid, gid)
            for x in archivos:
                os.chown(os.path.join(raiz, x), uid, gid)
    except (KeyError, ValueError, OSError, AttributeError):
        pass


def menu():
    print("=" * 60)
    print("  cor.aye - Recuperador de archivos para pendrives")
    print("  Solo lee el pendrive: no modifica nada en el.")
    print("=" * 60)
    if os.name == "nt":
        us = unidades_windows()
        print("\nPendrives detectados:", ", ".join(us) or "ninguno")
        origen = input("Letra del pendrive (ej. E): ").strip()
    else:
        print("\nPara ver los dispositivos: " + ("diskutil list" if
              sys.platform == "darwin" else "lsblk"))
        origen = input("Dispositivo (ej. /dev/sdb1): ").strip()
    if not origen:
        sys.exit("No elegiste ningun pendrive.")
    print("\nQue paso con los archivos?")
    print("  1) Los borre")
    print("  2) El pendrive se formateo, pide formatear o esta danado")
    todo = input("Opcion [1]: ").strip() == "2"
    defecto = os.path.join(carpeta_usuario(), "Recuperados_" +
                           datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    destino = input(f"\nCarpeta donde guardar\n[Enter = {defecto}]: ").strip() or defecto
    return origen, destino, todo


def main():
    ap = argparse.ArgumentParser(description="cor.aye: recupera archivos de un pendrive.")
    ap.add_argument("origen", nargs="?")
    ap.add_argument("destino", nargs="?")
    ap.add_argument("--todo", action="store_true",
                    help="buscar en todo el pendrive, no solo en el espacio libre")
    a = ap.parse_args()
    if a.origen and not a.destino:
        ap.error("falta la carpeta de destino")
    origen, destino, todo = (a.origen, a.destino, a.todo) if a.origen else menu()
    origen, destino = normalizar(origen), os.path.abspath(destino)
    try:
        if mismo_disco(origen, destino):
            sys.exit("\nERROR: la carpeta de destino esta en el mismo pendrive.\n"
                     "Eso podria destruir lo que queres recuperar. Elegi otra.")
        nuevo = not os.path.exists(destino)
        try:
            recuperar(origen, destino, todo)
        finally:
            if nuevo:
                devolver_duenio(destino)
    except PermissionError as e:
        sys.exit(f"\nERROR de permisos: {e}\nEjecuta el programa como administrador "
                 "(Windows) o con sudo (Linux/Mac).")
    except OSError as e:
        sys.exit(f"\nERROR: {e}")
    except KeyboardInterrupt:
        sys.exit("\nCancelado. Lo recuperado hasta ahora quedo guardado.")


def main_exe():
    """Version .exe: la ventana espera antes de cerrarse para poder leer el resultado."""
    codigo = 0
    try:
        main()
    except SystemExit as e:
        codigo = e.code if isinstance(e.code, int) else 1 if e.code else 0
        if isinstance(e.code, str):
            print(e.code)
    except Exception:
        import traceback
        traceback.print_exc()
        codigo = 1
    try:
        input("\nPresiona Enter para cerrar...")
    except EOFError:
        pass
    sys.exit(codigo)


if __name__ == "__main__":
    if getattr(sys, "frozen", False) and len(sys.argv) == 1:
        main_exe()
    else:
        main()
