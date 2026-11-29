from PIL import Image, ImageDraw

size = 256
image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((8, 8, 248, 248), radius=60, fill="#6C5CE7")
draw.line([(76, 165), (76, 94), (184, 68), (184, 137)], fill="white", width=14, joint="curve")
draw.line([(76, 112), (184, 87)], fill="white", width=14)
draw.ellipse((50, 153, 101, 191), fill="white")
draw.ellipse((158, 125, 209, 163), fill="white")
image.save("assets/app.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
