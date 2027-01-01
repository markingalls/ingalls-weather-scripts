# Question card

Square post (2160 × 2160 PNG) with one big question for followers, the logo
and "Ingalls Weather", in the logo's own colors.

```bash
./setup.sh   # once: Pillow and Poppins
python build_graphic.py "What was your favorite weather event of *2026?*"
```

- `*Asterisks*` mark the words shown in blue (optional).
- Lines break automatically at the largest type that fits. To choose the
  breaks, use `|`: `"Rain | or *snow?*"`.
- Keep it short. Text that would need very small type stops with an error.
- The card lands in `output/`, named after the question; `-o` picks another
  path.

Colors, type sizes and logo placement are constants at the top of
`build_graphic.py`.
