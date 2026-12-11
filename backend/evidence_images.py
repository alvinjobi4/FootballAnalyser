"""Decode exact cited source frames; never substitute a nearby keyframe."""
import io

from .vision import frames


def images_for(source, indices):
    wanted=set(indices)
    images={}
    for i,_,frame in frames(source):
        if i not in wanted:
            continue
        scale=min(1,720/max(frame.width,frame.height))
        image=frame.reformat(width=max(1,round(frame.width*scale)),height=max(1,round(frame.height*scale))).to_image()
        buffer=io.BytesIO()
        image.save(buffer,"JPEG",quality=82)
        images[i]=buffer.getvalue()
        if len(images)==len(wanted):
            break
    if images.keys()!=wanted:
        raise ValueError("Cited source frame is unavailable.")
    return images

