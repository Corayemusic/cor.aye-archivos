# cor.aye: recuperador de pendrives

Programa gratuito que recupera archivos borrados de pendrives y tarjetas de memoria. Solo lee el pendrive: no escribe nada en él.

**Versión de prueba:** se probó en Windows, Mac y Linux con discos virtuales FAT32 y exFAT. Todavía no se probó con un pendrive físico.

## Uso

Antes que nada, no guardes nada nuevo en el pendrive. Después:

- **Windows:** descargá [cor.aye.exe](https://github.com/Corayemusic/cor.aye-archivos/releases/latest/download/cor.aye.exe), abrilo y aceptá el permiso de administrador. No hay que instalar nada.
- **Mac y Linux:** copiá la carpeta `recuperador` a la computadora y ejecutá `sudo python3 recuperar.py`. Necesita Python 3.8 o superior.
- **Windows con Python instalado:** también podés abrir `INICIAR_EN_WINDOWS.bat`.

## Archivos

- `recuperador/`: el programa.
- `index.html`: la web, con el programa adentro. Se genera, no se edita a mano.
- `plantilla.html`: el diseño y los textos de la web.
- `reparar-word.js`: el reparador de Word que va al final de la web. `reparar-word.html` solo redirige ahí.
- `pruebas/`: pruebas automáticas, que corren en GitHub con Windows y Mac.
- `icono.ico`: el ícono del `.exe`.
- `armar.py`: genera `index.html`. Ejecutalo después de cambiar el programa o la plantilla.

## Publicar el .exe

En la pestaña Actions, elegí "Armar el .exe" y tocá "Run workflow". GitHub lo arma, lo prueba y lo publica en Releases.
