# Fonts

## Montserrat-BlackItalic.ttf

Montserrat by Julieta Ulanovsky, Sol Matas, Juan Pablo del Peral and Jacques Le
Bailly, licensed under the SIL Open Font License, Version 1.1.

The full licence text is in [`OFL.txt`](OFL.txt). The OFL permits bundling and
redistribution with software, including commercially, provided the licence
travels with the font and the font is not sold on its own.

Upstream: <https://github.com/JulietaUla/Montserrat>

## Using a different font

shortsmith does not require Montserrat. Point `captions.font_candidates` at any
TrueType file:

```toml
[captions]
font_candidates = ["/path/to/YourFont-BlackItalic.ttf"]
```

Candidates are tried in order, and the first one that exists wins. If none are
found, a bold oblique system font is used, and failing that Pillow's bitmap
default — captions will render, they will just look wrong. Run
`shortsmith doctor` to see which case you are in.

Heavy weights work best: the stroke outline needs thick stems to sit against,
and a Black or ExtraBold italic is what gives the style its punch.
