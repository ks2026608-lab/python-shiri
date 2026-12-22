"""绘制拾日的日出与对勾图标，导出 Windows 多分辨率图标。"""
from pathlib import Path
from PIL import Image, ImageDraw

assets = Path(__file__).resolve().parent
# 用四倍画布绘制，缩小时平滑圆角和斜线。
image = Image.new("RGBA", (1024, 1024))
draw = ImageDraw.Draw(image)
for y in range(1024):
    t = y / 1023
    color = tuple(round(a + (b - a) * t) for a, b in zip((18, 170, 146), (3, 74, 76)))
    draw.line((0, y, 1023, y), fill=color)

# 旭日和远山。近处的白色山谷同时是待办清单的完成标记。
draw.ellipse((268, 148, 690, 570), fill="#ffce70")
draw.polygon([(0, 500), (238, 339), (580, 553), (1024, 284),
              (1024, 1024), (0, 1024)], fill="#64d5b3")
draw.polygon([(0, 396), (500, 659), (1024, 339),
              (1024, 1024), (0, 1024)], fill="#067569")
draw.polygon([(0, 786), (1024, 484), (1024, 1024), (0, 1024)], fill="#045755")
points = [(206, 541), (433, 741), (828, 353)]
draw.line(points, fill="white", width=102, joint="curve")
for x, y in points:
    draw.ellipse((x-51, y-51, x+51, y+51), fill="white")
mask = Image.new("L", image.size)
ImageDraw.Draw(mask).rounded_rectangle((16, 16, 1007, 1007), radius=235, fill=255)
image.putalpha(mask)
logo = image.resize((256, 256), Image.Resampling.LANCZOS)
logo.save(assets / "shiri.png")
logo.save(assets / "shiri.ico", sizes=[(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)])
