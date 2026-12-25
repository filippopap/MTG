"""Rendering helpers: original cached images, high-quality display scaling."""
import math
import tkinter as tk
try:
    from PIL import Image, ImageTk
except ImportError:
    Image=ImageTk=None

HD_AVAILABLE=Image is not None

def fit_size(width,height,max_width,max_height):
    scale=min(max_width/width,max_height/height,1.0)
    return max(1,round(width*scale)),max(1,round(height*scale))

def rotate_clockwise(rows):
    if not rows:return []
    return [list(row) for row in zip(*rows[::-1])]

def resized_bitmap(path,max_width,max_height,rotate=False):
    """High-quality resize at the exact displayed pixel dimensions, no source modification."""
    if not HD_AVAILABLE:raise RuntimeError("Pillow non disponibile")
    with Image.open(path) as raw:
        image=raw.convert("RGBA")
    size=fit_size(*image.size,max_width,max_height)
    if size!=image.size:image=image.resize(size,Image.Resampling.LANCZOS)
    if rotate:image=image.transpose(Image.Transpose.ROTATE_270)
    return image

def render_photo(master,path,max_width,max_height,rotate=False):
    if HD_AVAILABLE:
        image=resized_bitmap(path,max_width,max_height,rotate)
        return ImageTk.PhotoImage(image,master=master)
    # Preserve usability if the optional dependency cannot be installed.
    raw=tk.PhotoImage(master=master,file=path)
    factor=max(1,math.ceil(raw.height()/max_height),math.ceil(raw.width()/max_width))
    img=raw.subsample(factor)
    if rotate:
        try:
            rows=[list(img.tk.splitlist(r)) for r in img.tk.splitlist(img.tk.call(str(img),"data"))]
            if len(rows)!=img.height() or any(len(row)!=img.width() for row in rows):raise ValueError("Unexpected image data")
        except (tk.TclError,ValueError,TypeError):
            rows=[["#%02x%02x%02x"%img.get(x,y) for x in range(img.width())] for y in range(img.height())]
        rot=tk.PhotoImage(master=master,width=img.height(),height=img.width())
        rot.put(" ".join("{"+ " ".join(row)+"}" for row in rotate_clockwise(rows)))
        img=rot
    return img
