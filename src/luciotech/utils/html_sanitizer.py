"""Limpieza del HTML clínico antes de imprimirlo (§8 y §13.1).

El diagnóstico, el trabajo realizado y las recomendaciones se guardan como HTML porque el
editor de texto enriquecido los produce. Ese HTML puede acabar con restos de un pegado desde
otra aplicación —etiquetas `script`, estilos, imágenes locales, manejadores de eventos— que no
tienen nada que hacer en un documento que se entrega al cliente.

`sanitize_html` deja solo el formato que Qt sabe pintar y que el técnico usa de verdad:
párrafos, saltos, negritas, cursivas, listas, tablas y poco más. Todo lo demás se descarta
junto con su contenido, y el texto que queda se vuelve a escapar.
"""

from __future__ import annotations

from html import escape
from html.parser import HTMLParser

# Etiquetas de formato que se conservan. `a` se deja fuera a propósito: el texto del enlace
# se queda, pero sin `href` no se puede colar un `javascript:` ni una ruta local.
ALLOWED_TAGS = frozenset(
    {
        "p",
        "br",
        "div",
        "span",
        "b",
        "strong",
        "i",
        "em",
        "u",
        "s",
        "strike",
        "del",
        "ins",
        "sub",
        "sup",
        "ul",
        "ol",
        "li",
        "blockquote",
        "pre",
        "code",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "hr",
        "table",
        "thead",
        "tbody",
        "tfoot",
        "tr",
        "td",
        "th",
        "caption",
        "dl",
        "dt",
        "dd",
    }
)
VOID_TAGS = frozenset({"br", "hr"})
# Etiquetas que se eliminan con todo lo que llevan dentro. Un `<script>` no es solo la
# etiqueta: su contenido tampoco debe acabar en el papel.
DROP_WITH_CONTENT = frozenset(
    {
        "script",
        "style",
        "iframe",
        "object",
        "embed",
        "svg",
        "math",
        "form",
        "input",
        "button",
        "select",
        "textarea",
        "link",
        "meta",
        "base",
        "video",
        "audio",
        "canvas",
        "template",
        "noscript",
        "applet",
    }
)
# Únicos atributos que se conservan: las tablas pegadas suelen traer celdas combinadas.
ALLOWED_ATTRIBUTES = frozenset({"colspan", "rowspan"})


class _Sanitizer(HTMLParser):
    """Reconstruye el HTML permitido y cierra las etiquetas que quedaron abiertas."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._open: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in DROP_WITH_CONTENT:
            self._skip_depth += 1
            return
        if self._skip_depth or tag not in ALLOWED_TAGS:
            return
        if tag in VOID_TAGS:
            self.parts.append(f"<{tag} />")
            return
        self._open.append(tag)
        self.parts.append(f"<{tag}{self._attributes(tag, attrs)}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """`<br/>` y compañía: no abren nada, así que no hay que cerrarlos."""
        if tag in DROP_WITH_CONTENT:
            return
        if self._skip_depth or tag not in ALLOWED_TAGS:
            return
        self.parts.append(f"<{tag}{self._attributes(tag, attrs)} />")

    def handle_endtag(self, tag: str) -> None:
        if tag in DROP_WITH_CONTENT:
            if self._skip_depth:
                self._skip_depth -= 1
            return
        if self._skip_depth or tag not in ALLOWED_TAGS or tag in VOID_TAGS:
            return
        if tag not in self._open:
            return
        # Cierra lo que haya por encima: un `<b><i></b>` deja el `<i>` cerrado aquí.
        while self._open:
            open_tag = self._open.pop()
            self.parts.append(f"</{open_tag}>")
            if open_tag == tag:
                break

    def handle_data(self, data: str) -> None:
        if self._skip_depth or not data:
            return
        self.parts.append(escape(data, quote=False))

    def close(self) -> None:
        super().close()
        while self._open:
            self.parts.append(f"</{self._open.pop()}>")

    def _attributes(self, tag: str, attrs: list[tuple[str, str | None]]) -> str:
        if tag not in {"td", "th"}:
            return ""
        kept: list[str] = []
        for name, value in attrs:
            if name not in ALLOWED_ATTRIBUTES or value is None:
                continue
            if not value.strip().isdigit():
                continue
            kept.append(f' {name}="{value.strip()}"')
        return "".join(kept)


def sanitize_html(html: str | None) -> str:
    """Devuelve el HTML limpio; cadena vacía si no había nada que imprimir."""
    if not html or not html.strip():
        return ""
    parser = _Sanitizer()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # noqa: BLE001 - un HTML roto no puede impedir imprimir
        # Si el analizador se atasca con una entrada absurda, se imprime como texto plano.
        return escape(html, quote=False)
    return "".join(parser.parts)
