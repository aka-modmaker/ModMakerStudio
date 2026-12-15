"""Draw the Mod Maker Studio app icon (Blueprint style: ink tile, faint grid, white M, blue slash) and write
app_icon.ico (16-256 px) and app_icon.png next to this script. Run once; the build only uses the results."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
INK, GRID, PAPER, BLUE, BLUE_LIGHT = (21, 23, 28), (44, 50, 64), (246, 247, 244), (30, 70, 224), (92, 128, 255)
SIZE = 1024


def font(size):
    for name in ('segoeuib.ttf', 'arialbd.ttf', 'YuGothB.ttc'):
        try:
            return ImageFont.truetype(str(Path('C:/Windows/Fonts') / name), size)
        except OSError:
            continue
    return ImageFont.load_default()


def draw(size=SIZE, detail=True):
    image = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(image)
    s = size / SIZE
    margin, radius = 40 * s, 190 * s
    d.rounded_rectangle((margin, margin, size - margin, size - margin), radius=radius, fill=INK)
    if detail:
        # blueprint grid inside the tile
        tile = Image.new('L', (size, size), 0)
        td = ImageDraw.Draw(tile)
        td.rounded_rectangle((margin, margin, size - margin, size - margin), radius=radius, fill=255)
        grid = Image.new('RGBA', (size, size), (0, 0, 0, 0))
        gd = ImageDraw.Draw(grid)
        step = 96 * s
        position = margin + step
        while position < size - margin:
            gd.line((position, margin, position, size - margin), fill=GRID, width=max(1, round(4 * s)))
            gd.line((margin, position, size - margin, position), fill=GRID, width=max(1, round(4 * s)))
            position += step
        image.paste(grid, (0, 0), Image.composite(grid, Image.new('RGBA', (size, size)), tile).split()[3])
        # corner marks like a drawing sheet
        mark, inset, width = 90 * s, 120 * s, max(2, round(14 * s))
        for x, y, dx, dy in ((inset, inset, 1, 1), (size - inset, inset, -1, 1), (inset, size - inset, 1, -1), (size - inset, size - inset, -1, -1)):
            d.line((x, y, x + dx * mark, y), fill=PAPER, width=width)
            d.line((x, y, x, y + dy * mark), fill=PAPER, width=width)
    # white M, left of centre so the slash fits on the right
    letter = font(round(600 * s))
    box = d.textbbox((0, 0), 'M', font=letter)
    width_m, height_m = box[2] - box[0], box[3] - box[1]
    left = size * 0.40 - width_m / 2 - box[0]
    top = size / 2 - height_m / 2 - box[1] + 10 * s
    d.text((left, top), 'M', font=letter, fill=PAPER)
    # the blue slash of "Mod Maker / Studio"
    thickness = 92 * s
    x1, y1, x2, y2 = size * 0.69, size * 0.76, size * 0.87, size * 0.24
    d.polygon([(x1 - thickness / 2, y1), (x1 + thickness / 2, y1), (x2 + thickness / 2, y2), (x2 - thickness / 2, y2)], fill=BLUE_LIGHT)
    return image


def build():
    big = draw()
    big.resize((256, 256), Image.Resampling.LANCZOS).save(HERE / 'app_icon.png')
    # small sizes are drawn without the grid and corner marks so they stay sharp
    sizes = [16, 24, 32, 48, 64, 128, 256]
    frames = [(draw(SIZE, detail=n >= 48)).resize((n, n), Image.Resampling.LANCZOS) for n in sizes]
    frames[-1].save(HERE / 'app_icon.ico', format='ICO', sizes=[(n, n) for n in sizes], append_images=frames[:-1])
    return frames


if __name__ == '__main__':
    build()
    print('app_icon.ico / app_icon.png を作成しました')
