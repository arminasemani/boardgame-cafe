"""Generate the multi-resolution .ico used by the Windows installer."""
from pathlib import Path
from PIL import Image, ImageDraw

size = 256
canvas = Image.new("RGBA", (size, size), "#172033")
draw = ImageDraw.Draw(canvas)
draw.rounded_rectangle((18, 18, 238, 238), radius=46, fill="#D97706")
draw.rounded_rectangle((36, 36, 220, 220), radius=32, fill="#FFF7E8")
# A friendly game die with three pips, balanced by a small coffee cup.
draw.rounded_rectangle((58, 56, 151, 149), radius=16, fill="#26354C")
for x, y in ((80, 78), (105, 102), (130, 126)):
    draw.ellipse((x - 9, y - 9, x + 9, y + 9), fill="#FFF7E8")
draw.rounded_rectangle((74, 164, 167, 194), radius=8, fill="#8D4B26")
draw.arc((150, 166, 190, 195), 270, 90, fill="#8D4B26", width=9)
draw.line((91, 155, 91, 136), fill="#D97706", width=7)
draw.line((112, 155, 112, 136), fill="#D97706", width=7)
draw.line((133, 155, 133, 136), fill="#D97706", width=7)

destination = Path(__file__).with_name("boardgame-cafe.ico")
canvas.save(destination, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print(destination)
