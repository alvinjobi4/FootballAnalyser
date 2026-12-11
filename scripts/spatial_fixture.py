"""Build a controlled, local calibration fixture from actual Xiph football frames."""
import sys

import av
import numpy as np


def build(source, target):
    offsets=[(.1,.1),(.9,.1),(.9,.9),(.1,.9),(.25,.45),(.72,.61)]
    rng=np.random.default_rng(52)
    markers=[rng.integers(0,255,size=(17,17,3),dtype=np.uint8) for _ in offsets]
    with av.open(source) as src,av.open(target,"w") as dst:
        enc=dst.add_stream("libx264",rate=10)
        enc.width,enc.height,enc.pix_fmt=352,288,"yuv420p"
        for i,f in enumerate(src.decode(video=0)):
            if i==30:
                break
            rgb=f.to_ndarray(format="rgb24")
            for (x,y),marker in zip(offsets,markers):
                col,row=round(x*351),round(y*287)
                rgb[row-8:row+9,col-8:col+9]=marker
            if i>=15:
                rgb=np.roll(rgb,8,axis=1)
            for packet in enc.encode(av.VideoFrame.from_ndarray(rgb,format="rgb24")):
                dst.mux(packet)
        for packet in enc.encode():
            dst.mux(packet)


if __name__=="__main__":
    build(*sys.argv[1:])

