# TheWhaleFiles — Guía de uso del logo

## 1. El logo
- **Idea:** la solapa de la carpeta tiene el perfil de una ballena. Abres el expediente y ahí está: las carteras de las "ballenas", en los documentos que declaran.
- **Versiones:**
  - horizontal (principal): `twf-horizontal.svg`
  - apilada: `twf-stacked.svg`
  - sólo símbolo: `twf-symbol.svg`
  - sólo logotipo: `twf-wordmark.svg`
- **Logotipo:** "thewhalefiles" en minúscula, en Inter Tight a peso 780 y convertido a trazos. El punto de la "i" es la misma cola de ballena del símbolo.
- **Símbolo pequeño:** `twf-symbol-small.svg`, para 32 px o menos. No lleva ojo y tiene el canal más ancho.

## 2. Espacio de respeto
Alrededor del logo hay que dejar libre **1 × C** por cada lado. **C** es la altura de la cola de la ballena del símbolo, más o menos un cuarto de su altura. Ese margen crece y encoge con el logo; nunca es una distancia fija.

## 3. Tamaño mínimo
| Versión | Pantalla | Impresión |
|---|---|---|
| Horizontal | 120 px de ancho | 30 mm de ancho |
| Apilada | 64 px de ancho | 16 mm de ancho |
| Símbolo | 33 px o más: `twf-symbol` · hasta 32 px: `twf-symbol-small` · favicon de 16 px: `favicon.ico` | 8 mm |

## 4. Color
| Nombre | HEX | RGB | CMYK (aprox.) | Pantone (aprox.) | Uso |
|---|---|---|---|---|---|
| Cobalto | `#494fdf` | 73 79 223 | 67 65 0 13 | 2726 C | Ballena, acento, color de la web |
| Cobalto profundo | `#2b2f9e` | 43 47 158 | 73 70 0 38 | 2736 C | Carpeta trasera sobre fondos claros |
| Cobalto claro | `#9a9ef5` | 154 158 245 | 37 36 0 4 | 2716 C | Carpeta trasera y cola sobre fondos oscuros |
| Tinta | `#111318` | 17 19 24 | 29 21 0 91 | Black 6 C | Logotipo |

El CMYK es una conversión directa desde RGB. El Pantone es la referencia más parecida, pero hay que confirmarlo con la guía física antes de imprimir.

**Contraste WCAG:**
- Cobalto sobre blanco: 6,1 : 1. Cumple AA, también en texto pequeño.
- Tinta sobre blanco: 18,6 : 1.
- Cobalto claro sobre negro: 8,6 : 1.
- No usar cobalto claro sobre blanco (2,5 : 1).

**Combinaciones aprobadas:**
- Color completo sobre blanco o gris muy claro.
- Versión "sobre oscuro" (`*-on-dark.svg`) sobre negro o casi negro.
- Blanco (`*-white.svg`) sobre cobalto.
- Negro (`*-black.svg`) sobre blanco cuando sólo hay una tinta.

Sobre una foto: la versión blanca o la negra, en una zona tranquila, o el icono de app (símbolo blanco sobre el cuadrado cobalto).

## 5. Tipografía
- Titulares y logotipo: Inter Tight.
- Texto: Inter.
- Las dos son de licencia abierta (SIL Open Font License) y ya están en `app/static/fonts`.
- El logotipo se entrega ya convertido a trazos: no hay que escribirlo con la fuente.

## 6. Qué no hacer
- No estirar ni deformar el logo.
- No usar colores fuera de la paleta.
- No girarlo.
- No añadirle sombras, contornos, degradados ni efectos.
- No cerrar el canal blanco entre la ballena y la carpeta: sin él, en un solo color, la ballena desaparece.
- No usar la versión a color completo sobre el cobalto: la ballena se funde con el fondo.
- No reordenar ni cambiar el tamaño de las piezas de una composición.
- No volver a escribir el logotipo tecleándolo.

## 7. Archivos
| Carpeta | Contenido |
|---|---|
| raíz | Másters SVG: símbolo (normal, pequeño, sobre oscuro), horizontal, apilada y logotipo, en color y sobre oscuro |
| `lockups/` | Composiciones en negro, blanco y cobalto (SVG) y PNG de 1200 px, también en color |
| `web/` | `favicon.ico`, `favicon.svg`, PNG de 16/32/48, `apple-touch-icon`, iconos 192/512 y *maskable*, `site.webmanifest`, `head-snippet.html` y las variantes del símbolo (negro, blanco, cobalto, cuadrado, icono de app) |
| `slides/`, `presentacion.html` | Presentación con maquetas: web, pestaña, icono de app, perfil social, README y pegatina |

## 8. Notas de entrega
- **Lo que está hecho en los másters:**
  - El ojo es un hueco real.
  - El canal es un desplazamiento calculado del perfil de la ballena, simplificado a 72 puntos.
  - No hay máscaras, texto ni imágenes incrustadas.
- **Pruebas pasadas:**
  - 16, 32 y 48 px.
  - Un color, en negro y en blanco.
  - Invertido.
  - Fondos de foto y de trama.
  - Espejo y giro.
  - Comparación con Docker, Whalar y HBase.
- **Pendiente:** búsqueda de marca registrada antes de registrarla o imprimirla. Este diseño no garantiza que esté libre.
