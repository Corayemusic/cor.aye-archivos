# cor.aye: recuperador de pendrives

Programa gratuito que recupera archivos borrados de pendrives y tarjetas de memoria. Solo lee el pendrive: no escribe nada en él. Necesita Python 3.8 o superior.

**Versión de prueba:** se probó en Windows, Mac y Linux con discos virtuales FAT32 y exFAT. Todavía no se probó con un pendrive físico.

## Uso

Antes que nada, no guardes nada nuevo en el pendrive. Copiá la carpeta `recuperador` a la computadora y:

- **Windows:** abrí `INICIAR_EN_WINDOWS.bat` y aceptá el permiso de administrador.
- **Mac y Linux:** ejecutá `sudo python3 recuperar.py`.

## Archivos

- `recuperador/`: el programa.
- `index.html`: la web, con el programa adentro. Se genera, no se edita a mano.
- `plantilla.html`: el diseño y los textos de la web.
- `pruebas/`: pruebas automáticas, que corren en GitHub con Windows y Mac.
- `armar.py`: genera `index.html`. Ejecutalo después de cambiar el programa o la plantilla.
