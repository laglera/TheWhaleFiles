# Fuente del logo

Los SVG de `brand/` salen de estos dos scripts. No se editan a mano.

- `kit.py`: geometría del símbolo (perfil de la ballena, canal y ojo) y composiciones.
- `outline.py`: convierte el logotipo en trazos a partir de `app/static/fonts/inter-tight-latin.woff2`.

Para regenerar, hacen falta `fonttools` y `brotli`:

```bash
python -m venv /tmp/fontenv && /tmp/fontenv/bin/pip install fonttools brotli
cd brand/fuente && /tmp/fontenv/bin/python kit.py
```

Las variantes a un color, los iconos web y la presentación se generaron con los scripts de
[logo-design-skill](https://github.com/kaankiziltug/logo-design-skill) (`export_variants.py` y `presentation_board.py`).
