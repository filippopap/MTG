"""Generate source image assets from the user-supplied artwork, not a build."""
from pathlib import Path
from math import hypot
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/"assets/branding"
WEB=ROOT/"frontend/public/icons"
ANDROID=ROOT/"mobile/android/native/res"
BG=(16,21,33)

def save(image,path):
    path.parent.mkdir(parents=True,exist_ok=True)
    image.save(path,format="PNG",optimize=True)

def square(image,size,fraction=1,background=None):
    """Preserve aspect ratio and center the image."""
    canvas=Image.new("RGBA",(size,size),background or (0,0,0,0))
    logo=image.copy()
    logo.thumbnail((round(size*fraction),round(size*fraction)),Image.Resampling.LANCZOS)
    canvas.alpha_composite(logo,((size-logo.width)//2,(size-logo.height)//2))
    return canvas.convert("RGB") if background else canvas

def safe_circle(logo,size,radius,background=None):
    """Keep the supplied silhouette inside the platform's safe circle."""
    alpha=logo.getchannel("A")
    bounds=alpha.point(lambda x:255 if x>=8 else 0).getbbox()
    cropped=logo.crop(bounds)
    mask=cropped.getchannel("A").point(lambda x:255 if x>=8 else 0)
    # Calculate the maximum radius about the center using row bounds.
    cx,cy=cropped.width/2,cropped.height/2
    extent=max(hypot(x-cx,y-cy) for y in range(mask.height)
               if (b:=mask.crop((0,y,mask.width,y+1)).getbbox()) for x in (b[0],b[2]))
    factor=size*radius/extent
    resized=cropped.resize((max(1,round(cropped.width*factor)),max(1,round(cropped.height*factor))),Image.Resampling.LANCZOS)
    canvas=Image.new("RGBA",(size,size),background or (0,0,0,0))
    canvas.alpha_composite(resized,((size-resized.width)//2,(size-resized.height)//2))
    return canvas.convert("RGB") if background else canvas

def main():
    dark=Image.open(SOURCE/"mtg-deck-studio.webp").convert("RGBA")
    transparent=Image.open(SOURCE/"mtg-deck-studio-transparent.webp").convert("RGBA")
    bbox=transparent.getchannel("A").point(lambda x:255 if x>=8 else 0).getbbox()
    transparent=transparent.crop(bbox)
    for size in (192,512):
        save(square(dark,size,background=BG),WEB/f"icon-{size}.png")
        save(safe_circle(transparent,size,.38,BG),WEB/f"maskable-{size}.png")
    save(square(dark,180,background=BG),WEB/"apple-touch-icon.png")
    save(square(transparent,96,.94),WEB/"brand-96.png")
    # Density-independent adaptive foreground, plus legacy density-specific launcher icons.
    save(safe_circle(transparent,432,.29),ANDROID/"drawable-nodpi/studio_launcher_foreground.png")
    for density,size in (("mdpi",48),("hdpi",72),("xhdpi",96),("xxhdpi",144),("xxxhdpi",192)):
        save(square(dark,size,background=BG),ANDROID/f"mipmap-{density}/studio_launcher.png")

if __name__=="__main__":main()
