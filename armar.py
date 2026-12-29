"""Genera index.html con la version actual del programa adentro."""
import json, pathlib
aqui = pathlib.Path(__file__).parent
prog = aqui / "recuperador"
datos = {n: (prog / n).read_bytes().decode("utf-8")
         for n in ("recuperar.py", "INICIAR_EN_WINDOWS.bat")}
txt = json.dumps(datos, ensure_ascii=False).replace("<", "\\u003c")
html = (aqui / "plantilla.html").read_text("utf-8").replace("__ARCHIVOS__", txt)
html = html.replace("__WORD__", (aqui / "reparar-word.js").read_text("utf-8"))
(aqui / "index.html").write_text(html, "utf-8")
