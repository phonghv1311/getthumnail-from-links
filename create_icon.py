"""Draw the app's original icon locally; no downloaded assets or fonts."""
from pathlib import Path

from PIL import Image, ImageDraw


def main():
    assets = Path(__file__).parent / 'assets'
    assets.mkdir(exist_ok=True)
    scale = 4
    image = Image.new('RGBA', (256 * scale, 256 * scale))
    draw = ImageDraw.Draw(image)

    def box(coords, radius, fill, outline=None, width=1):
        draw.rounded_rectangle(tuple(c * scale for c in coords), radius * scale,
                               fill=fill, outline=outline, width=width * scale)

    box((4, 4, 252, 252), 55, '#087E80')
    box((39, 49, 217, 172), 19, '#FFFFFF')
    box((49, 59, 207, 162), 11, '#075B60')
    draw.polygon([(110 * scale, 83 * scale), (110 * scale, 139 * scale),
                  (155 * scale, 111 * scale)], fill='#FFFFFF')
    box((42, 193, 143, 206), 6, '#FFFFFF')
    box((42, 217, 112, 230), 6, '#B8E8E2')
    box((169, 189, 218, 232), 12, '#FFCA70')
    draw.line([(180 * scale, 211 * scale), (189 * scale, 220 * scale),
               (207 * scale, 201 * scale)], fill='#075B60', width=6 * scale,
              joint='curve')
    image = image.resize((256, 256), Image.Resampling.LANCZOS)
    image.save(assets / 'app.png')
    image.save(assets / 'app.ico', sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    print('Created assets/app.ico and assets/app.png')


if __name__ == '__main__':
    main()
