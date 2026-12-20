"""Convert a local picture to the exact external-screen BMP format."""
import argparse
from pathlib import Path
from PIL import Image,ImageOps

def convert(source,destination,fit='contain'):
    with Image.open(source) as source_image:
        im=ImageOps.exif_transpose(source_image).convert('RGBA')
        bg=Image.new('RGBA',im.size,'white');bg.alpha_composite(im);im=bg.convert('L')
    if fit=='cover':im=ImageOps.fit(im,(758,1024),Image.Resampling.LANCZOS)
    else:
        im=ImageOps.contain(im,(758,1024),Image.Resampling.LANCZOS)
        canvas=Image.new('L',(758,1024),255);canvas.paste(im,((758-im.width)//2,(1024-im.height)//2));im=canvas
    # L->P preserves every luminance byte; palette is explicitly grayscale.
    pal=Image.frombytes('P',im.size,im.tobytes());pal.putpalette([v for i in range(256) for v in (i,i,i)])
    destination=Path(destination);destination.parent.mkdir(parents=True,exist_ok=True)
    pal.save(destination,format='BMP');return destination

if __name__=='__main__':
    p=argparse.ArgumentParser(description='BMP заставки DEXP: 758x1024, 8 бит, без сжатия')
    p.add_argument('source');p.add_argument('destination');p.add_argument('--fit',choices=('contain','cover'),default='contain')
    args=p.parse_args();print(convert(args.source,args.destination,args.fit))
