#!/usr/bin/env python3
"""Runs the same commands with this project's ffmpeg and with a reference ffmpeg, and compares what comes out.

usage: compare.py --ours DIR [--reference ffmpeg] [--work DIR] [name ...]

Each case is one of these:
  same    both programs write per-frame MD5s, which must agree
  file    both programs write a file, and the bytes must agree
  back    ours writes a file, and the reference must decode it to what ours was given
  near    both write raw data, which must agree to a PSNR in decibels
  h264    the reference's x264 or libvpx writes a stream, and both must decode it to the same pictures
  vp8
  vp9
"""
import argparse, math, os, re, shutil, struct, subprocess, sys
from pathlib import Path
from array import array

V = "-f lavfi -i testsrc=duration=1:size=320x240:rate=25"
V2 = "-f lavfi -i testsrc=duration=1:size=176x144:rate=10"
S = "-f lavfi -i sine=duration=1:frequency=440"
SS = "-f lavfi -i aevalsrc='0.4*sin(2*PI*440*t)|0.3*sin(2*PI*330*t)':d=1:s=44100"
YUV = "-i yuv420.y4m"
YUV444 = "-i yuv444.y4m"
RGB = "-i rgb.avi"
PCM = "-i stereo.wav"
MONO = "-i mono.wav"

# Inputs that the reference makes.
SETUP = [
    f"{V} -pix_fmt yuv420p yuv420.y4m",
    f"{V} -pix_fmt yuv444p yuv444.y4m",
    f"{V} -pix_fmt yuv422p yuv422.y4m",
    f"{V} -c:v rawvideo -pix_fmt bgr24 rgb.avi",
    f"{SS} -c:a pcm_s16le stereo.wav",
    f"{S} -c:a pcm_s16le mono.wav",
    f"{SS} -c:a pcm_s24le s24.wav",
    f"{SS} -c:a pcm_f32le f32.wav",
    f"{SS} -c:a pcm_alaw alaw.wav",
    f"{SS} -c:a pcm_mulaw mulaw.wav",
    f"{SS} -c:a pcm_u8 u8.wav",
    f"{SS} -c:a adpcm_ima_wav ima.wav",
    f"{SS} -c:a adpcm_ms ms.wav",
    f"{SS} -c:a flac stereo.flac",
    f"{SS} -c:a flac -sample_fmt s32 s24.flac",
    f"{SS} stereo.aiff",
    f"{SS} stereo.au",
    f"{V2} anim.gif",
    f"{V2} -pix_fmt rgb24 -frames:v 3 rgb%d.png",
    f"{V2} -pix_fmt rgba -frames:v 1 rgba.png",
    f"{V2} -pix_fmt gray -frames:v 1 gray.png",
    f"{V2} -pix_fmt pal8 -frames:v 1 pal.png",
    f"{V2} -pix_fmt monob -frames:v 1 mono.png",
    f"{V2} -pix_fmt rgb24 -frames:v 1 -pred mixed mixed.png",
    f"{V2} -frames:v 1 one.bmp",
    f"{V2} -frames:v 1 one.ppm",
    f"{V2} -frames:v 1 one.pgm",
    f"{V2} -frames:v 1 one.pam",
    f"{V2} -frames:v 1 one.qoi",
    f"{V2} -frames:v 1 -q:v 2 one.jpg",
    f"{V2} -frames:v 1 -pix_fmt yuvj444p j444.jpg",
    f"{V2} -frames:v 1 -pix_fmt yuvj422p j422.jpg",
    f"{V} {S} -c:v mjpeg -c:a pcm_s16le both.avi",
    f"{V} {S} -c:v libx264 -preset medium -crf 23 -pix_fmt yuv420p -c:a aac -b:a 128k av.mp4",
    f"{V} {SS} -c:v libx264 -g 8 -bf 2 -pix_fmt yuv420p -c:a aac -movflags +frag_keyframe+empty_moov+default_base_moof frag.mp4",
    f"{V} {SS} -c:v mjpeg -c:a pcm_s16le pcm.mov",
    f"{SS} -c:a pcm_s24le s24.mov",
    f"{SS} -c:a flac -strict -2 flac.mp4",
    f"{SS} -c:a libmp3lame mp3.mp4",
    f"{V} {S} -c:v libx264 -pix_fmt yuv420p -c:a aac -metadata title=Trial -metadata:s:a:0 language=deu av.mkv",
    f"{V} {SS} -c:v libvpx-vp9 -deadline realtime -cpu-used 8 -c:a libopus vp9.webm",
    f"{SS} -c:a libvorbis vorbis.ogg",
    f"{SS} -c:a libvorbis -q:a 1 vorbis.mka",
    f"{V} {SS} -c:v libvpx -b:v 300k -c:a libvorbis -pix_fmt yuv420p vp8.webm",
    f"{V} -c:v libvpx-vp9 -deadline realtime -cpu-used 8 vp9.ivf",
    f"{V} -c:v libvpx -deadline realtime -cpu-used 8 vp8.ivf",
    f"{SS} -c:a flac flac.ogg",
    f"{SS} -c:a libopus opus.ogg",
    f"{SS} -c:a libopus -application voip -b:a 20k voice.ogg",
    f"{S} -c:a libopus -application voip -b:a 32k -frame_duration 60 both.ogg",
    f"{SS} -c:a libopus -application voip -b:a 24k -fec 1 -packet_loss 20 -cutoff 8000 opus.webm",
    f"{SS} -c:a libopus -frame_duration 2.5 -b:a 160k opus.mp4",
    f"{SS} -c:a libopus opus.ts",
    "-i sub.srt sub.vtt",
    "-i sub.srt sub.ass",
    f"{V} -i sub.srt -pix_fmt yuv420p -c:s mov_text sub.mp4",
    f"{V} -i sub.srt -pix_fmt yuv420p sub.mkv",
    f"{V} {S} -c:v libx264 -pix_fmt yuv420p -c:a aac av.ts",
    "-i av.mp4 -i chapters.txt -map_metadata 1 -c copy chap.mkv",
    "-i av.mp4 -i chapters.txt -map_metadata 1 -c copy chap.mp4",
    f"{SS} -c:a aac -b:a 96k stereo.aac",
    f"{SS} -c:a libmp3lame -b:a 128k stereo.mp3",
    f"{S} -c:a libmp3lame -q:a 4 vbr.mp3",
    f"{SS} -c:a libmp3lame -ar 22050 -b:a 48k half.mp3",
    f"{S} -c:a libmp3lame -ar 8000 -b:a 16k low.mp3",
    f"{SS} -c:a mp2 -b:a 192k stereo.mp2",
    f"{S} -c:a mp2 -ar 24000 -b:a 48k half.mp2",
    f"{S} -af 'pan=5.1|c0=c0|c1=0.5*c0|c2=0.3*c0|c3=0.2*c0|c4=0.4*c0|c5=0.1*c0' -c:a aac -b:a 256k six.m4a",
    "-i six.m4a -c:a libvorbis six.ogg",
    "-i six.m4a -c:a libopus -mapping_family 1 -b:a 256k sixopus.ogg",
    f"{S} -c:a aac -ar 16000 -b:a 24k low.m4a",
    f"{V} -c:v libx264 -bf 0 -pix_fmt yuv420p plain.h264",
]

SAME = {
    "mp4-copy": "-i av.mp4 -map 0 -c copy",
    "frag-copy": "-i frag.mp4 -map 0 -c copy",
    "mov-copy": "-i pcm.mov -map 0 -c copy",
    "mov": "-i pcm.mov",
    "mov24": "-i s24.mov",
    "mov-seek": "-ss 0.5 -i pcm.mov",
    "mp4-seek-copy": "-ss 0.5 -i av.mp4 -map 0 -c copy",
    "mkv-copy": "-i av.mkv -map 0 -c copy",
    "mkv-seek-copy": "-ss 0.5 -i av.mkv -map 0 -c copy",
    "ogg-flac": "-i flac.ogg",
    "ogg-copy": "-i vorbis.ogg -c copy",
    "ogg-opus-copy": "-i opus.ogg -c copy",
    "ts-opus-copy": "-i opus.ts -c copy",
    "webm-copy": "-i vp9.webm -map 0 -c copy",
    "ivf-copy": "-i vp9.ivf -c copy",
    "ivf-seek": "-ss 0.5 -i vp9.ivf",
    "vp9-resize": "-i resize.ivf -autoscale 0",
    "vp9-resize-crop": "-i resize.ivf -vf crop=32:32",
    "ts-copy": "-i av.ts -map 0 -c copy",
    "adts-copy": "-i stereo.aac -c copy",
    "mp3-copy": "-i stereo.mp3 -c copy",
    "vbr-copy": "-i vbr.mp3 -c copy",
    "mp4-flac": "-i flac.mp4",
    "mp4-mp3-copy": "-i mp3.mp4 -c copy",
    "testsrc": V,
    "testsrc-rates": "-f lavfi -i testsrc=size=640x360:rate=30000/1001:duration=1",
    "smptebars": "-f lavfi -i smptebars=duration=0.2",
    "smptebars-size": "-f lavfi -i smptebars=duration=0.2:size=1280x720 -pix_fmt yuv420p",
    "rgbtestsrc": "-f lavfi -i rgbtestsrc=duration=0.2 -pix_fmt rgba",
    "yuvtestsrc": "-f lavfi -i yuvtestsrc=duration=0.2",
    "color": "-f lavfi -i color=red:duration=0.2 -pix_fmt yuv420p",
    "color-name": "-f lavfi -i color=c=SteelBlue:s=64x48:d=0.2 -pix_fmt yuv444p",
    "sine": S,
    "sine-beep": "-f lavfi -i sine=frequency=500:beep_factor=4:duration=2:sample_rate=48000",
    "anullsrc": "-f lavfi -i anullsrc=d=0.3",
    "aevalsrc": SS + " -c:a pcm_s16le",
    "y4m": YUV,
    "y4m-444": YUV444,
    "y4m-422": "-i yuv422.y4m",
    "avi-raw": RGB,
    "avi-both": "-i both.avi -map 0:a",
    "wav": PCM,
    "wav-s24": "-i s24.wav -c:a pcm_s24le",
    "wav-s24-s16": "-i s24.wav",
    "wav-f32": "-i f32.wav -c:a pcm_f32le",
    "wav-f32-s16": "-i f32.wav",
    "wav-alaw": "-i alaw.wav",
    "wav-mulaw": "-i mulaw.wav",
    "wav-u8": "-i u8.wav",
    "wav-u8-copy": "-i u8.wav -c copy",
    "wav-ima": "-i ima.wav",
    "wav-ms": "-i ms.wav",
    "wav-ima-copy": "-i ima.wav -c copy",
    "flac": "-i stereo.flac",
    "flac-24": "-i s24.flac -c:a pcm_s24le",
    "flac-copy": "-i stereo.flac -c copy",
    "aiff": "-i stereo.aiff",
    "au": "-i stereo.au",
    "gif": "-i anim.gif",

    "png-series": "-i rgb%d.png",
    "png-rgba": "-i rgba.png",
    "png-gray": "-i gray.png",
    "png-pal": "-i pal.png",
    "png-mono": "-i mono.png",
    "png-mixed": "-i mixed.png",
    "bmp": "-i one.bmp",
    "ppm": "-i one.ppm",
    "pgm": "-i one.pgm",
    "pam": "-i one.pam",
    "qoi": "-i one.qoi",
    "jpg": "-i one.jpg",
    "jpg-444": "-i j444.jpg",
    "jpg-422": "-i j422.jpg",
    "mjpeg-avi": "-i both.avi -map 0:v",
    "alaw-out": PCM + " -c:a pcm_alaw",
    "mulaw-out": PCM + " -c:a pcm_mulaw",
    "s8-out": PCM + " -c:a pcm_s8",
    "s32be-out": PCM + " -c:a pcm_s32be",
    "f64-out": PCM + " -c:a pcm_f64le",
    # Times
    "t": YUV + " -t 0.5",
    "ss-in": "-ss 0.4 " + YUV,
    "ss-in-t": "-ss 0.2 -t 0.4 " + YUV,
    "ss-out": YUV + " -ss 0.4",
    "ss-out-to": YUV + " -ss 0.2 -to 0.6",
    "frames": YUV + " -frames:v 7",
    "r-up": YUV + " -r 50 -fps_mode cfr",
    "r-down": YUV + " -r 10",
    "r-ntsc": YUV + " -r 30000/1001",
    "r-in": "-r 5 " + YUV,
    "audio-ss": "-ss 0.31 " + PCM,
    "audio-ss-t": "-ss 0.31 -t 0.2 " + PCM,
    "audio-out-ss": PCM + " -ss 0.31 -t 0.2",
    "both": "-i both.avi",
    "both-maps": "-i both.avi -map 0:1 -map 0:0",
    "two-inputs": YUV + " " + PCM,
    "loop-stream": "-stream_loop 2 " + YUV,
    "itsoffset": "-itsoffset 0.5 " + YUV + " -fps_mode passthrough",
    # Filters
    "hflip": YUV + " -vf hflip",
    "vflip": YUV + " -vf vflip",
    "hflip-rgb": RGB + " -vf hflip",
    "transpose-1": YUV + " -vf transpose=1",
    "transpose-0": YUV + " -vf transpose=0",
    "transpose-2": YUV444 + " -vf transpose=2",
    "transpose-3": RGB + " -vf transpose=3",
    "crop": YUV + " -vf crop=100:80:20:10",
    "crop-center": YUV + " -vf crop=iw/2:ih/2",
    "crop-move": YUV + " -vf 'crop=100:100:n*2:t*10'",
    "pad": YUV + " -vf pad=400:300:40:30:red",
    "pad-expr": YUV444 + " -vf 'pad=iw*2:ih:(ow-iw)/2:0:color=blue'",
    "fps": YUV + " -vf fps=10",
    "fps-up": YUV + " -vf fps=60",
    "setpts": YUV + " -vf setpts=2*PTS",
    "setpts-n": YUV + " -vf 'setpts=N/(50*TB)' -fps_mode passthrough",
    "trim": YUV + " -vf trim=0.2:0.6,setpts=PTS-STARTPTS",
    "trim-frames": YUV + " -vf trim=start_frame=3:end_frame=9",
    "select": YUV + " -vf 'select=not(mod(n\\,3))' -fps_mode passthrough",
    "select-expr": YUV + " -vf 'select=between(t\\,0.2\\,0.5)' -fps_mode passthrough",
    "reverse": YUV + " -vf reverse",
    "loop": YUV + " -vf loop=2:5:3",
    "tile": YUV + " -vf tile=3x2",
    "tile-margin": YUV + " -vf tile=2x2:margin=4:padding=6:color=red",
    "negate": YUV + " -vf negate",
    "negate-rgb": RGB + " -vf negate",
    "lutyuv": YUV + " -vf 'lutyuv=y=val*0.8:u=128:v=maxval-val'",
    "lutrgb": RGB + " -vf 'lutrgb=r=negval:g=val/2'",
    "eq-bright": YUV + " -vf eq=brightness=0.1:contrast=1.2",
    "eq-sat": YUV + " -vf eq=saturation=1.5",
    "eq-gamma": YUV + " -vf eq=gamma=1.4",
    "hue": YUV + " -vf hue=h=60",
    "hue-s": YUV + " -vf hue=s=0.5",
    "curves": RGB + " -vf curves=preset=vintage",
    "curves-master": RGB + " -vf \"curves=master='0/0 0.4/0.6 1/1'\"",
    "mixer": RGB + " -vf colorchannelmixer=.3:.4:.3:0:.3:.4:.3:0:.3:.4:.3",
    "drawbox": YUV + " -vf drawbox=20:30:100:60:red@0.5:t=4",
    "drawbox-fill": YUV + " -vf drawbox=x=20:y=30:w=100:h=60:color=blue:t=fill",
    "drawgrid": YUV + " -vf drawgrid=w=32:h=32:t=2:c=white@0.5",
    "fade": YUV + " -vf fade=in:0:10",
    "fade-out": YUV + " -vf fade=t=out:st=0.4:d=0.5",
    "fade-color": "-i rgb.avi" + " -vf fade=in:0:10:color=white",
    "boxblur": YUV + " -vf boxblur=3:1",
    "boxblur-2": YUV + " -vf boxblur=2:2:1:1",
    "unsharp": YUV + " -vf unsharp=5:5:1.0",
    "unsharp-blur": YUV + " -vf unsharp=7:7:-1.5:5:5:0.5",
    "sobel": YUV + " -vf sobel",
    "split-stack": YUV + " -filter_complex 'split[a][b];[b]hflip[c];[a][c]hstack'",
    "vstack": YUV + " -i yuv420.y4m -filter_complex vstack",
    "xstack": YUV + " -filter_complex 'split=4[a][b][c][d];[a][b][c][d]xstack=inputs=4:layout=0_0|w0_0|0_h0|w0_h0'",
    "overlay": YUV + " -i yuv420.y4m -filter_complex '[1:v]crop=80:60[b];[0:v][b]overlay=20:30'",
    "overlay-move": YUV + " -i yuv420.y4m -filter_complex '[1:v]crop=80:60[b];[0:v][b]overlay=x=n*3:y=t*50'",
    "overlay-alpha": YUV + " -f lavfi -i color=red@0.5:s=64x64:d=1,format=yuva420p -filter_complex '[0:v][1:v]overlay=10:10'",
    "blend-avg": YUV + " -i yuv420.y4m -filter_complex '[1:v]hflip[b];[0:v][b]blend=all_mode=average'",
    "blend-screen": YUV + " -i yuv420.y4m -filter_complex '[1:v]hflip[b];[0:v][b]blend=all_mode=screen'",
    "blend-expr": YUV + " -i yuv420.y4m -filter_complex \"[1:v]hflip[b];[0:v][b]blend=all_expr='A*(1-X/W)+B*(X/W)'\"",
    "tblend": YUV + " -vf tblend=all_mode=difference",
    "concat": YUV + " -i yuv420.y4m -filter_complex 'concat=n=2:v=1:a=0'",
    "concat-av": "-i both.avi -i both.avi -filter_complex '[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]' -map '[v]' -map '[a]'",
    "geq": YUV + " -vf \"geq=lum='p(X,Y)*0.5+X/4':cb=128:cr=128\"",
    "extractplanes": YUV + " -vf extractplanes=u",
    "alphaextract": "-i rgba.png -vf format=yuva420p,alphaextract",
    "alphamerge": YUV + " -i yuv420.y4m -filter_complex '[1:v]format=gray[a];[0:v][a]alphamerge'",
    "colorkey": RGB + " -vf colorkey=red:0.3:0.1,format=rgba",
    "setsar": YUV + " -vf setsar=4/3",
    "setdar": YUV + " -vf setdar=16/9",
    "tpad": YUV + " -vf tpad=start=3:stop=2:stop_mode=clone",
    "format-gray": YUV + " -vf format=gray",
    # Conversions of format and size
    "fmt-nv12": YUV + " -pix_fmt nv12",
    "fmt-gray": YUV + " -pix_fmt gray",
    "fmt-yuyv": "-i yuv422.y4m -pix_fmt yuyv422",
    "fmt-bgr-rgb": RGB + " -pix_fmt rgb24",
    "fmt-rgba": RGB + " -pix_fmt rgba",
    # Sound
    "volume": PCM + " -af volume=0.5",
    "volume-db": PCM + " -af volume=-6dB",
    "volume-f32": "-i f32.wav -af volume=0.5 -c:a pcm_f32le",
    "afade": PCM + " -af afade=t=in:d=0.5",
    "afade-out": PCM + " -af afade=t=out:st=0.5:d=0.4:curve=qsin",
    "atrim": PCM + " -af atrim=0.2:0.6,asetpts=PTS-STARTPTS",
    "areverse": PCM + " -af areverse",
    "adelay": PCM + " -af 'adelay=100|200'",
    "amix": PCM + " -i mono.wav -filter_complex '[1:a]aformat=sample_fmts=fltp:channel_layouts=stereo[b];[0:a][b]amix=inputs=2:duration=shortest'",
    "amerge": MONO + " -i mono.wav -filter_complex amerge",
    "pan": PCM + " -af 'pan=mono|c0=0.5*c0+0.5*c1'",
    "pan-swap": PCM + " -af 'pan=stereo|c0=c1|c1=c0'",
    "channelsplit": PCM + " -filter_complex 'channelsplit[a][b]' -map '[a]' -map '[b]'",
    "mono-down": PCM + " -ac 1",
    "stereo-up": MONO + " -ac 2",
    "lowpass": PCM + " -af lowpass=f=300",
    "highpass": PCM + " -af highpass=f=1000",
    "bandpass": PCM + " -af bandpass=f=400",
    "bass": PCM + " -af bass=g=6",
    "treble": PCM + " -af treble=g=-6",
    "equalizer": PCM + " -af equalizer=f=440:t=q:w=1:g=-10",
    "aecho": PCM + " -af aecho=0.8:0.9:60:0.4",
    "apad": PCM + " -af apad=pad_dur=0.2",
    "asetrate": PCM + " -af asetrate=48000",
}

FILE = {
    "wav-file": (PCM, "wav"),
    "wav-s24-file": ("-i s24.wav -c copy", "wav"),
    "wav-f32-file": ("-i f32.wav -c copy", "wav"),
    "wav-alaw-file": ("-i alaw.wav -c copy", "wav"),
    "wav-ima-file": ("-i ima.wav -c copy", "wav"),
    "wav-ms-file": ("-i ms.wav -c copy", "wav"),
    "y4m-file": (YUV, "y4m"),
    "y4m-444-file": (YUV444, "y4m"),
    "yuv-file": (YUV, "yuv"),
    "ppm-file": (V2 + " -frames:v 1", "ppm"),
    "bmp-file": (V2 + " -frames:v 1", "bmp"),
    "srt-file": ("-i sub.srt", "srt"),
    "srt-copy-file": ("-i sub.srt -c copy", "srt"),
    "srt-vtt-file": ("-i sub.srt", "vtt"),
    "srt-vtt-srt-file": ("-i sub.vtt", "srt"),
    "srt-mp4-file": ("-i sub.mp4", "srt"),
    "srt-mkv-file": ("-i sub.mkv", "srt"),
    "srt-ass-file": ("-i sub.ass", "srt"),
    "srt-ass-copy-file": ("-i sub.mkv -c copy", "ass"),
    "srt-cut-file": ("-ss 1 -i sub.srt -t 2", "srt"),
    "srt-late-file": ("-i sub.srt -ss 1.5", "vtt"),
    "srt-short-file": ("-t 2 -i sub.srt", "srt"),
    "srt-cut-copy-file": ("-ss 1 -t 2 -i sub.srt -c copy", "srt"),
    "srt-offset-file": ("-itsoffset 1.5 -i sub.srt", "srt"),
    "meta-file": ("-i chapters.txt", "ffmeta"),
    "meta-mkv-file": ("-i chap.mkv", "ffmeta"),
    "meta-mp4-file": ("-i chap.mp4", "ffmeta"),
    "meta-cut-file": ("-ss 0.2 -t 0.4 -i chap.mkv", "ffmeta"),
    "meta-late-file": ("-i chap.mkv -ss 0.2 -t 0.4", "ffmeta"),
    "aiff-file": (PCM, "aiff"),
    "au-file": (PCM, "au"),
    "qoi-file": (V2 + " -frames:v 1 -pix_fmt rgb24", "qoi"),
    "md5": (YUV + " -f md5", "txt"),
    "crc": (PCM + " -f crc", "txt"),
    "framecrc": ("-i both.avi -c copy -f framecrc", "txt"),
    "s16le": (PCM + " -f s16le", "raw"),
}

# Written by ours, then decoded by both.
BACK = {
    "png-back": (V2 + " -frames:v 1", "png", "-pix_fmt rgb24"),
    "png-rgba-back": ("-i rgba.png", "png", "-pix_fmt rgba"),
    "png-gray-back": ("-i gray.png", "png", "-pix_fmt gray"),
    "flac-back": (PCM, "flac", ""),
    "flac-24-back": ("-i s24.wav -c:a flac", "flac", "-c:a pcm_s24le"),
    "avi-back": (YUV + " " + PCM + " -c:v rawvideo -c:a pcm_s16le", "avi", ""),
    "h264-mp4-back": (YUV + " -c:v h264 -g 10", "mp4", "~"),
    "h264-ts-back": (YUV + " -c:v h264 -preset ultrafast -coder 0", "ts", "~"),
    "h264-raw-back": (YUV + " -c:v h264 -preset slow -crf 30", "h264", "~"),
    "mp4-copy-back": ("-i av.mp4 -map 0 -c copy", "mp4", "-map 0 -c copy"),
    "mov-copy-back": ("-i pcm.mov -map 0 -c copy", "mov", "-map 0 -c copy"),
    "mp4-frag-back": ("-i av.mp4 -map 0:v -c copy -movflags +frag_keyframe+empty_moov", "mp4", "~-c copy"),
    "mp4-fast-back": ("-i av.mp4 -map 0 -c copy -movflags +faststart", "mp4", "-map 0 -c copy"),
    "mp4-pcm-back": (PCM + " -c:a pcm_s16le", "mov", "-c copy"),
    "mp4-ipcm-back": (PCM + " -c:a pcm_s16le", "mp4", "-c copy"),
    "mov-24-back": ("-i s24.wav -c copy", "mov", "~-c copy"),
    "mp4-flac-back": ("-i stereo.flac -c copy", "mp4", "-c copy"),
    "mp4-mp3-back": ("-i mp3.mp4 -c copy", "mp4", "-c copy"),
    "mov-mjpeg-back": ("-i both.avi -c copy", "mov", "-c copy"),
    "mkv-copy-back": ("-i av.mkv -map 0 -c copy", "mkv", "-map 0 -c copy"),
    "mp4-mkv-back": ("-i av.mp4 -map 0 -c copy", "mkv", "~-map 0 -c copy"),
    "mkv-mp4-back": ("-i av.mkv -map 0 -c copy", "mp4", "~-map 0 -c copy"),
    "ogg-flac-back": (PCM, "ogg", ""),
    "ivf-copy-back": ("-i vp8.ivf -c copy", "ivf", "-c copy"),
    "webm-copy-back": ("-i vp9.webm -map 0 -c copy", "webm", "-map 0 -c copy"),
    "mkv-flac-back": (PCM + " -c:a flac", "mka", "~"),
    "mkv-pcm-back": (PCM + " -c:a pcm_s24le", "mkv", "~"),
    "mkv-mjpeg-back": ("-i both.avi -c copy", "mkv", "~-c copy"),
    "ts-copy-back": ("-i av.ts -map 0 -c copy", "ts", "-map 0 -c copy"),
    "mp4-ts-back": ("-i av.mp4 -map 0 -c copy", "ts", "~-map 0 -c copy"),
    "ts-mp4-back": ("-i av.ts -map 0 -c copy", "mp4", "~-map 0 -c copy"),
    "ts-mkv-back": ("-i av.ts -map 0 -c copy", "mkv", "~-map 0 -c copy"),
    "mp4-adts-back": ("-i av.mp4 -map 0:a -c copy", "aac", "~-c copy"),
    "adts-mp4-back": ("-i stereo.aac -c copy", "mp4", "~-c copy"),
    "mp3-copy-back": ("-i stereo.mp3 -c copy", "mp3", "-c copy"),
    "mp3-mkv-back": ("-i vbr.mp3 -c copy", "mkv", "~-c copy"),
    "mp3-tags-back": ("-i stereo.mp3 -c copy -metadata title=Trial -metadata artist=Nobody", "mp3", "-c copy"),
    "gif-copy": ("-i anim.gif -c copy", "gif", "~-pix_fmt rgb24"),
    "ima-back": (PCM + " -c:a adpcm_ima_wav", "wav", "~"),
    "ms-back": (PCM + " -c:a adpcm_ms", "wav", "~"),
    "gif-back": ("-i anim.gif", "gif", "-pix_fmt rgb24"),
    "qoi-back": ("-i rgba.png", "qoi", "-pix_fmt rgba"),
    "pam-back": ("-i rgba.png", "pam", "-pix_fmt rgba"),
}

# Compared as raw data, to a PSNR.
NEAR = {
    "scale-down": (YUV + " -vf scale=160:120", "yuv420p", 45),
    "scale-up": (YUV + " -vf scale=640:480", "yuv420p", 45),
    "scale-odd": (YUV + " -vf scale=250:-2", "yuv420p", 40),
    "scale-bilinear": (YUV + " -vf scale=200:150:flags=bilinear", "yuv420p", 40),
    "scale-lanczos": (YUV + " -vf scale=200:150:flags=lanczos", "yuv420p", 40),
    "scale-area": (YUV + " -vf scale=160:120:flags=area", "yuv420p", 40),
    "scale-near": (YUV + " -vf scale=200:150:flags=neighbor", "yuv420p", 25),
    "yuv-rgb": (YUV444, "rgb24", 40),
    "yuv420-rgb": (YUV, "rgb24", 30),
    "yuv420-444": (YUV, "yuv444p", 40),
    "rgb-yuv": (RGB, "yuv444p", 45),
    "rgb-yuv420": (RGB, "yuv420p", 40),
    "rgb-full": (RGB, "yuvj444p", 45),
    "rotate": (YUV + " -vf rotate=PI/6", "yuv420p", 35),
    "gblur": (YUV + " -vf gblur=sigma=2", "yuv420p", 35),
    "resample-48": (PCM + " -ar 48000", "s16le", 60),
    "resample-22": (PCM + " -ar 22050", "s16le", 60),
    "resample-8": (PCM + " -ar 8000", "s16le", 50),
    # Decoders of lossy sound may round differently, but not by more than 1.
    "aac": ("-i stereo.aac", "s16le", 90),
    "aac-mp4": ("-i av.mp4 -vn", "s16le", 90),
    "aac-mkv": ("-i av.mkv -vn", "s16le", 90),
    "aac-ts": ("-i av.ts -vn", "s16le", 90),
    "aac-frag": ("-i frag.mp4 -vn", "s16le", 90),
    "aac-six": ("-i six.m4a", "s16le", 90),
    "aac-low": ("-i low.m4a", "s16le", 90),
    "vorbis": ("-i vorbis.ogg", "s16le", 90),
    "vorbis-seek": ("-ss 0.5 -i vorbis.ogg", "s16le", 90),
    "vorbis-mka": ("-i vorbis.mka", "s16le", 90),
    "vorbis-six": ("-i six.ogg", "s16le", 90),
    # FFmpeg's own decoder rounds voices up to 48 kHz in another way than the standard's.
    "opus": ("-c:a libopus -i opus.ogg", "s16le", 80),
    "opus-seek": ("-ss 0.5 -c:a libopus -i opus.ogg", "s16le", 80),
    "opus-voice": ("-c:a libopus -i voice.ogg", "s16le", 80),
    "opus-both": ("-c:a libopus -i both.ogg", "s16le", 80),
    "opus-webm": ("-c:a libopus -i opus.webm", "s16le", 80),
    "opus-webm-seek": ("-ss 0.5 -c:a libopus -i opus.webm", "s16le", 80),
    "opus-mp4": ("-c:a libopus -i opus.mp4", "s16le", 80),
    "opus-ts": ("-c:a libopus -i opus.ts", "s16le", 80),
    "opus-six": ("-c:a libopus -i sixopus.ogg", "s16le", 80),
    "mp3": ("-i stereo.mp3", "s16le", 90),
    "mp3-vbr": ("-i vbr.mp3", "s16le", 90),
    "mp3-mp4": ("-i mp3.mp4", "s16le", 90),
    "mp3-half": ("-i half.mp3", "s16le", 90),
    "mp3-low": ("-i low.mp3", "s16le", 90),
    "mp2": ("-i stereo.mp2", "s16le", 90),
    "mp2-half": ("-i half.mp2", "s16le", 90),
    # Ours encodes, and what the reference makes of it must be near the source.
    "jpeg-encode": (YUV + " -c:v mjpeg -q:v 2", "@avi", 38),
    "h264-encode": (YUV + " -c:v h264 -crf 20", "@mp4", 40),
    "h264-encode-rate": (YUV + " -c:v libx264 -b:v 600k", "@mkv", 33),
    "h264-encode-baseline": (YUV + " -c:v h264 -profile:v baseline -qp 14", "@ts", 45),
    "vp8-encode": (YUV + " -c:v libvpx -crf 10", "@webm", 40),
    "vp8-encode-rate": (YUV + " -b:v 400k", "@webm", 40),
    "vp8-encode-fast": (YUV + " -c:v vp8 -crf 20 -deadline realtime", "@mkv", 35),
    "aac-encode": (PCM + " -c:a aac -b:a 160k", "@m4a", 30),
    "opus-encode": (PCM + " -ar 48000 -c:a libopus -b:a 128k", "@ogg", 18),
    "opus-encode-short": (PCM + " -ar 48000 -c:a libopus -frame_duration 5 -b:a 128k", "@webm", 14),
    "opus-encode-six": ("-i six.m4a -ar 48000 -c:a libopus -mapping_family 1 -b:a 384k", "@ogg", 18),
    "mp3-encode": (PCM + " -c:a libmp3lame -b:a 192k", "@mp3", 30),
    "mp3-encode-vbr": (PCM + " -c:a mp3 -q:a 2", "@mp4", 25),
    "mp3-encode-half": (PCM + " -ar 24000 -b:a 80k", "@mp3", 20),
}

# What ffprobe says must be the same to the letter. `%` stands for the file.
STREAMS = "-show_format -show_streams"
PROBE = {
    "limit": ("-read_intervals %+#3 -show_entries packet=stream_index,pts -of csv %", "av.mp4 av.mkv"),
    "limit-video": ("-read_intervals %+#5 -select_streams v:0 -show_entries packet=stream_index,pts -of json %", "av.mp4 av.mkv"),
    "limit-count": ("-read_intervals %+#4 -count_packets -show_entries stream=index,nb_read_packets -of csv %", "av.mp4 stereo.wav"),
    "default": (f"{STREAMS} %", "av.mp4 av.mkv stereo.mp3 stereo.wav s24.wav ima.wav alaw.wav stereo.flac rgb1.png vorbis.ogg opus.ogg opus.mp4 opus.webm flac.ogg vp8.webm vp9.webm sub.srt sub.vtt sub.ass sub.mkv"),
    "json": (f"{STREAMS} -of json %", "av.mp4 stereo.wav"),
    "json-compact": (f"{STREAMS} -of json=c=1 %", "av.mkv stereo.wav"),
    "csv": (f"{STREAMS} -of csv %", "av.mp4 stereo.mp3"),
    "compact": (f"{STREAMS} -of compact=nk=1:p=0 %", "av.mkv stereo.flac"),
    "flat": (f"{STREAMS} -of flat %", "av.mp4 stereo.wav"),
    "ini": (f"{STREAMS} -of ini %", "av.mkv stereo.wav"),
    "bare": ("-show_entries format=duration -of default=nw=1:nk=1 %", "av.mp4 av.mkv av.ts stereo.mp3 both.avi stereo.wav six.m4a"),
    "some": ("-show_entries stream=index,codec_name:stream_tags=language -of csv=p=0 %", "av.mp4 stereo.wav"),
    "packets": ("-show_entries packet=stream_index,pts,pts_time,dts,duration,size,pos -of csv %", "opus.ts av.mp4 frag.mp4 stereo.mp3 stereo.aac stereo.wav both.avi stereo.flac vp9.webm vp9.ivf vp8.ivf vorbis.ogg opus.ogg flac.ogg"),
    "frames": ("-show_entries frame=media_type,key_frame,pts,pts_time,pkt_dts,duration,pkt_pos,pkt_size,pict_type,nb_samples -of csv %", "av.mp4 av.mkv both.avi mp3.mp4 vbr.mp3 stereo.wav"),
    "mixed": ("-show_entries packet=pts:frame=pts,nb_samples -of flat %", "av.mp4 stereo.wav"),
    "mixed-json": ("-show_entries packet=pts,size:frame=pts,pict_type -of json %", "both.avi stereo.wav"),
    "xml": (f"{STREAMS} -of xml %", "av.mp4 stereo.wav"),
    "xml-full": ("-show_format -of xml=q=1 %", "av.mp4"),
    "chapters": ("-show_chapters %", "chap.mkv chap.mp4"),
    "chapters-json": ("-show_chapters -show_programs -of json %", "chap.mkv chap.mp4 av.mp4"),
    "chapters-xml": ("-show_chapters -of xml %", "chap.mkv av.mp4"),
    "chapters-ini": ("-show_chapters -of ini %", "chap.mkv av.mp4"),
    "count": ("-count_frames -count_packets -show_entries stream=nb_read_frames,nb_read_packets %", "av.mp4 av.mkv stereo.mp3"),
}

# Files that are written out before anything else.
LISTS = {
    "sub.srt": "1\n00:00:00,500 --> 00:00:01,800\nHello <i>there</i>, world\n\n2\n00:00:02,000 --> 00:00:03,250\nTwo lines\nand <b>bold</b> or <font color=\"#ff0000\">red</font>\n\n3\n00:00:03,300 --> 00:00:04,000 \n- <u>One</u>\n- Two {\\an8}top\n",
    "chapters.txt": ";FFMETADATA1\ntitle=The whole\\; file\\=1\nartist=Some\\\none\n# A remark\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=300\ntitle=First \"part\" <one>\n[CHAPTER]\nTIMEBASE=1/10\nSTART=3\nEND=7\ntitle=Zweiter Teil \u00fc\n[CHAPTER]\nSTART=700000000\nEND=1000000000\ntitle=Third\nNOTE=x\n",
    "same.txt": "file 'vp9.webm'\nfile 'vp9.webm'\n",
    "sound.txt": "file 'stereo.wav'\nfile 'stereo.wav'\n",
    "motion.txt": "file 'both.avi'\nfile 'both.avi'\n",
}
# Packets are copied, and must have the same times and sizes afterwards.
COPY = {
    "mp4-mkv": ("-i av.mp4", "mkv"),
    "mkv-mkv": ("-i av.mkv", "mkv"),
    "mkv-mp4": ("-i av.mkv", "mp4"),
    "mkv-mov": ("-i av.mkv", "mov"),
    "mkv-ts": ("-i av.mkv", "ts"),
    "avi-mp4": ("-i both.avi", "mp4"),
    "frag-mkv": ("-i frag.mp4", "mkv"),
    "webm-mkv": ("-i vp9.webm", "mkv"),
    "webm-ivf": ("-i vp9.webm", "ivf"),
    "ivf-webm": ("-i vp8.ivf", "webm"),
    "ogg-ogg": ("-i vorbis.ogg", "ogg"),
    "ogg-webm": ("-i vorbis.ogg", "webm"),
    "opus-mkv": ("-i opus.ogg", "mkv"),
    "opus-ts": ("-i sixopus.ogg", "ts"),
    "opus-mp4": ("-i sixopus.ogg", "mp4"),
    "opus-mp4-mkv": ("-i opus.mp4", "mkv"),
    "opus-ts-mkv": ("-i opus.ts", "mkv"),
    "chapters-mkv": ("-i av.mp4 -i chapters.txt -map_metadata 1", "mkv"),
    "chapters-mp4": ("-i av.mp4 -i chapters.txt", "mp4"),
    "chapters-mov": ("-ss 0.2 -t 0.4 -i chap.mkv", "mov"),
    "chapters-off": ("-i chap.mkv -map_chapters -1", "mkv"),
    "chapters-from": ("-i av.mp4 -i chap.mp4 -map 0 -map_chapters 1", "mkv"),
    "sub-mp4": ("-i sub.mp4 -map 0", "mp4"),
    "sub-mkv": ("-i sub.mkv -map 0", "mkv"),
    "sub-mkv-srt": ("-i sub.srt", "mkv"),
    "aac-mp4": ("-i stereo.aac", "mp4"),
    "mp3-mkv": ("-i stereo.mp3", "mkv"),
    "seek-mkv": ("-ss 0.5 -i av.mp4", "mkv"),
    "seek-mkv-mkv": ("-ss 0.3 -i av.mkv", "mkv"),
    "seek-mp4": ("-ss 0.4 -i av.mkv", "mp4"),
    "seek-ts": ("-ss 0.3 -i av.mp4", "ts"),
    "late-mp4": ("-i av.mp4 -ss 0.5", "mp4"),
    "late-avi-mp4": ("-i both.avi -ss 0.5", "mp4"),
    "until-mkv": ("-t 0.5 -i av.mp4", "mkv"),
    "until-mp4": ("-ss 0.2 -t 0.4 -i av.mkv", "mp4"),
    "until-avi": ("-to 0.6 -i both.avi", "avi"),
    "short": ("-i av.mp4 -t 0.5", "mkv"),
    "shortest": ("-i av.mp4 -i stereo.wav -map 0:v -map 1:a -shortest", "mkv"),
    "offset": ("-i av.mp4 -itsoffset 0.5 -i stereo.wav -map 0:v -map 1:a", "mkv"),
    "concat": ("-f concat -i same.txt", "mkv"),
    "concat-wav": ("-f concat -i sound.txt", "wav"),
    "concat-avi": ("-f concat -i motion.txt", "avi"),
}

# Streams with one feature each, made by x264.
P420 = "-pix_fmt yuv420p"
FADE = "-vf fade=in:0:12,fade=out:13:12"
NOISE = "-vf 'geq=random(1)*255:random(2)*255:random(3)*255'"
VP8 = {
    "plain": "-b:v 200k",
    "low": "-b:v 40k -auto-alt-ref 1 -lag-in-frames 16",
    "parts": "-b:v 600k -deadline realtime -cpu-used 8 -slices 4",
    "sharp": "-crf 10 -b:v 1M -g 9 -sharpness 5",
    "still": "-b:v 80k -error-resilient 1",
    "profile-1": "-b:v 80k -profile:v 1",
    "profile-2": "-b:v 80k -profile:v 2",
    "profile-3": "-b:v 80k -profile:v 3",
}
H264 = {
    "baseline": f"{P420} -profile:v baseline",
    "intra-vlc": f"{P420} -g 1 -coder 0 -x264-params 8x8dct=0",
    "intra": f"{P420} -g 1",
    "main": f"{P420} -profile:v main",
    "high-slow": f"{P420} -preset slower",
    "temporal": f"{P420} -x264-params direct=temporal:bframes=3:b-pyramid=normal:ref=4",
    "temporal-vlc": f"{P420} -x264-params direct=temporal:bframes=3:cabac=0:weightb=1",
    "spatial": f"{P420} -x264-params direct=spatial:bframes=5:b-pyramid=strict:b-adapt=0:partitions=all",
    "small-parts": f"{P420} -x264-params direct=auto:bframes=3:partitions=all:subme=9:ref=8:8x8dct=0",
    "small-parts-vlc": f"{P420} -x264-params direct=auto:bframes=3:partitions=all:subme=9:ref=8:cabac=0",
    "slices": f"{P420} -x264-params slices=4:bframes=2",
    "slices-vlc": f"{P420} -x264-params slice-max-mbs=17:bframes=2:cabac=0",
    "weights": f"{FADE} {P420} -x264-params weightp=2:bframes=2",
    "weights-vlc": f"{FADE} {P420} -x264-params weightp=2:bframes=0:cabac=0",
    "422": "-pix_fmt yuv422p -x264-params bframes=3",
    "422-vlc": "-pix_fmt yuv422p -x264-params bframes=3:cabac=0",
    "444": "-pix_fmt yuv444p -x264-params bframes=3",
    "444-vlc": "-pix_fmt yuv444p -x264-params bframes=3:cabac=0",
    "gray": "-pix_fmt gray -x264-params bframes=3",
    "lossless": f"{P420} -qp 0",
    "lossless-444": "-pix_fmt yuv444p -qp 0",
    "lossless-444-vlc": "-pix_fmt yuv444p -qp 0 -coder 0",
    "matrices": f"{P420} -x264-params cqm=jvt:bframes=2",
    "matrices-444": "-pix_fmt yuv444p -x264-params cqm=jvt:bframes=2",
    "coarse": f"{P420} -qp 51",
    "fine": f"{P420} -qp 1 -coder 0",
    "chroma-offset": f"{P420} -qp 40 -x264-params chroma-qp-offset=6:deblock=3,-3",
    "constrained": f"{P420} -x264-params constrained-intra=1:bframes=2",
    "refresh": f"{P420} -x264-params intra-refresh=1:keyint=20",
    "open-gop": f"{P420} -x264-params open-gop=1:keyint=10:bframes=3",
    "plain-blocks": f"{NOISE} {P420} -qp 1",
    "plain-blocks-vlc": f"{NOISE} {P420} -qp 1 -coder 0",
    "plain-blocks-444": f"{NOISE} -pix_fmt yuv444p -qp 1",
}


P2 = "-auto-alt-ref 1 -lag-in-frames 16 -frame-parallel 0 -cpu-used 1"
VP9 = {
    "plain": f"{P420} -b:v 200k -cpu-used 4",
    "slow": f"{P420} -b:v 80k -cpu-used 0",
    "realtime": f"{P420} -b:v 200k -deadline realtime -cpu-used 8 -g 7",
    "two-pass": f"{P420} -b:v 100k {P2}",
    "two-pass-422": f"-pix_fmt yuv422p -b:v 100k {P2}",
    "two-pass-440": f"-pix_fmt yuv440p -b:v 100k {P2}",
    "two-pass-444": f"-pix_fmt yuv444p -b:v 100k {P2}",
    "two-pass-odd": f"{P420} -vf scale=97:61 -b:v 60k {P2}",
    "two-pass-segments": f"{P420} -vf noise=alls=20:allf=t -b:v 200k -aq-mode 2 {P2}",
    "rgb": "-pix_fmt gbrp -b:v 200k -cpu-used 4",
    "lossless": f"{P420} -lossless 1 -cpu-used 4",
    "fine": f"{P420} -crf 4 -b:v 0 -cpu-used 4",
    "coarse": f"{P420} -crf 60 -b:v 0 -cpu-used 4",
    "cyclic": f"{P420} -b:v 60k -aq-mode 3 -cpu-used 5",
    "tiles": f"{P420} -vf scale=640:360 -b:v 400k -tile-columns 1 -tile-rows 2 -cpu-used 5",
    "sturdy": f"{P420} -b:v 200k -error-resilient 1 -cpu-used 5",
    "tiny": f"{P420} -vf scale=16:10 -b:v 20k {P2}",
}


def run(cmd, cwd):
    return subprocess.run(cmd, shell=True, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=300)


def frames(text):
    rows = []
    for line in text.splitlines():
        if line.startswith("#") or not line.strip():
            if line.startswith(("#tb", "#dimensions", "#sar", "#sample_rate")):
                rows.append(line)
            continue
        # Side data comes after the sixth field.
        rows.append(",".join(" ".join(line.split()).split(",")[:6]))
    return rows


def psnr(a, b, wide):
    n = min(len(a), len(b))
    if n == 0:
        return -1.0
    if wide:
        n -= n % 2
        x, y = array("h", a[:n]), array("h", b[:n])
        peak = 32767.0
    else:
        x, y = a[:n], b[:n]
        peak = 255.0
    s = sum((p - q) * (p - q) for p, q in zip(x, y))
    return 99.0 if s == 0 else 10 * math.log10(peak * peak * len(x) / s)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--ours", required=True)
    p.add_argument("--reference", default="ffmpeg")
    p.add_argument("--work", default="compare-work")
    p.add_argument("--strict", action="store_true", help="fail on any skipped reference case")
    p.add_argument("--verbose", action="store_true")
    p.add_argument("names", nargs="*")
    a = p.parse_args()
    work = os.path.abspath(a.work)
    os.makedirs(work, exist_ok=True)
    ours = os.path.join(os.path.abspath(a.ours), "ffmpeg") + " -v error -y"
    ref = a.reference + " -v error -nostdin -y -threads 1"
    for f, text in LISTS.items():
        Path(work, f).write_text(text)
    # VP9 whose size changes between key frames, which the reference can't make.
    shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "resize.ivf"), work)
    done = os.path.join(work, ".setup")
    if not os.path.exists(done) or Path(done).read_text() != "\n".join(SETUP):
        for s in SETUP:
            r = run(f"{ref} {s.replace(' -i ', ' -i ', 1)}", work)
            if r.returncode:
                sys.exit(f"setup failed: {s}\n{r.stderr}")
        Path(done).write_text("\n".join(SETUP))
    good, bad, skipped = 0, [], []

    def skip(name, result):
        skipped.append(name)
        print("skip", name, "the reference failed:", result.stderr.strip()[:200])

    def check(name, ok, why=""):
        nonlocal good
        if ok:
            good += 1
            if a.verbose:
                print("ok  ", name, why)
        else:
            bad.append(name)
            print("FAIL", name, why)

    def chosen(name):
        return not a.names or any(name == n or n.endswith("*") and name.startswith(n[:-1]) for n in a.names)

    for name, args in SAME.items():
        if not chosen(name):
            continue
        x = run(f"{ref} {args} -bitexact -f framemd5 -", work)
        y = run(f"{ours} {args} -bitexact -f framemd5 -", work)
        if x.returncode:
            skip(name, x)
            continue
        fx, fy = frames(x.stdout), frames(y.stdout)
        why = y.stderr.strip()[:300]
        if fx != fy and not why:
            k = next((i for i in range(min(len(fx), len(fy))) if fx[i] != fy[i]), min(len(fx), len(fy)))
            same = sum(1 for p, q in zip(fx, fy) if p == q)
            why = f"({same}/{len(fx)} lines agree, ours has {len(fy)})\n     want {fx[k] if k < len(fx) else '-'}\n     got  {fy[k] if k < len(fy) else '-'}"
        check(name, y.returncode == 0 and fx == fy and fx, why)
    for name, (args, ext) in FILE.items():
        if not chosen(name):
            continue
        x = run(f"{ref} {args} -bitexact ref-{name}.{ext}", work)
        y = run(f"{ours} {args} -bitexact our-{name}.{ext}", work)
        if x.returncode:
            skip(name, x)
            continue
        if y.returncode:
            check(name, False, y.stderr.strip()[:300])
            continue
        bx = Path(f"{work}/ref-{name}.{ext}").read_bytes()
        by = Path(f"{work}/our-{name}.{ext}").read_bytes()
        k = next((i for i in range(min(len(bx), len(by))) if bx[i] != by[i]), min(len(bx), len(by)))
        check(name, bx == by, f"{len(bx)} and {len(by)} bytes, first difference at {k}: {bx[k:k+16].hex()} {by[k:k+16].hex()}")
    for name, (args, ext, mode) in BACK.items():
        if not chosen(name):
            continue
        how = mode.lstrip("~")
        y = run(f"{ours} {args} back-{name}.{ext}", work)
        if y.returncode:
            check(name, False, y.stderr.strip()[:300])
            continue
        extra = "" if "-c copy" in args else how
        x = run(f"{ref} {args.replace('-c:a flac', '').replace('-c:v rawvideo -c:a pcm_s16le', '')} {extra} -bitexact -f framemd5 -", work)
        z = run(f"{ref} -i back-{name}.{ext} {how} -bitexact -f framemd5 -", work)
        w = run(f"{ours} -i back-{name}.{ext} {how} -bitexact -f framemd5 -", work)
        data = lambda t: [r.split(",")[-1].strip() for r in frames(t) if not r.startswith("#")]
        if ext in ("flac", "ogg"):
            # Frames are cut at other places, so only the whole can be compared.
            x = run(f"{ref} {args.replace('-c:a flac', '')} {how or '-c:a pcm_s16le'} -f md5 -", work)
            z = run(f"{ref} -i back-{name}.{ext} {how or '-c:a pcm_s16le'} -f md5 -", work)
            w = run(f"{ours} -i back-{name}.{ext} {how or '-c:a pcm_s16le'} -f md5 -", work)
            data = lambda t: t.strip()
        # A `~` marks what isn't the same as before, such as a codec that loses detail.
        lossy = mode.startswith("~")
        ok = (lossy or data(x.stdout) == data(z.stdout)) and data(z.stdout) == data(w.stdout) and not z.stderr and data(z.stdout)
        why = "" if ok else f"reference reads it back {'well' if data(x.stdout) == data(z.stdout) else 'wrong'}, ours {'the same' if data(z.stdout) == data(w.stdout) else 'otherwise'}: {z.stderr[:200]} {w.stderr[:200]}"
        check(name, ok and all(t.returncode == 0 for t in (x, z, w)), why)
    for name, (args, fmt, least) in NEAR.items():
        if not chosen(name):
            continue
        wide = fmt == "s16le" or PCM in args or "-c:a" in args
        out = "-f s16le" if wide else f"-pix_fmt {fmt} -f rawvideo"
        length = None
        comparisons = []
        if fmt[0] == "@":
            y = run(f"{ours} {args} near.{fmt[1:]}", work)
            plain = "-f s16le" if wide else "-pix_fmt yuv420p -f rawvideo"
            source = re.sub(r" -(c|b|q|crf|qp|profile)(:[av])? \S+", "", args) if wide else YUV
            comparisons.append(run(f"{ref} -i near.{fmt[1:]} {plain} our.raw", work))
            comparisons.append(run(f"{ref} {source} {plain} ref.raw", work))
            if wide:
                # Formats keep some of the padding, so the length must be that of the reference's own file.
                comparisons.append(run(f"{ref} {args} own.{fmt[1:]}", work))
                comparisons.append(run(f"{ref} -i own.{fmt[1:]} {plain} own.raw", work))
                if not any(t.returncode for t in comparisons):
                    length = os.path.getsize(f"{work}/own.raw")
        else:
            comparisons.append(run(f"{ref} {args} {out} ref.raw", work))
            y = run(f"{ours} {args} {out} our.raw", work)
        if y.returncode:
            check(name, False, y.stderr.strip()[:300])
            continue
        failed = next((t for t in comparisons if t.returncode), None)
        if failed:
            check(name, False, failed.stderr.strip()[:300])
            continue
        bx, by = Path(f"{work}/ref.raw").read_bytes(), Path(f"{work}/our.raw").read_bytes()
        d = psnr(bx, by, wide)
        if length is None:
            far = abs(len(bx) - len(by)) > (256 if wide else 0)
        else:
            far = length != len(by)
        check(name, d >= least and not far, f"{d:.1f} dB, {length or len(bx)} and {len(by)} bytes")
    ref_probe = a.reference[: -len("ffmpeg")] + "ffprobe -v error"
    our_probe = os.path.join(os.path.abspath(a.ours), "ffprobe") + " -v error"
    for name, (args, files) in PROBE.items():
        for f in files.split():
            full = f"probe-{name}-{f}"
            if not chosen(full):
                continue
            x, y = (run(f"{p} {args.removesuffix('%') + f}", work) for p in (ref_probe, our_probe))
            # Side data, which ours doesn't show, leaves commas behind.
            fx, fy = ([r.rstrip(",") for r in t.stdout.splitlines()] for t in (x, y))
            rows = [(p, q) for p, q in zip(fx, fy) if p != q]
            why = f"want {rows[0][0]}\n     got  {rows[0][1]}" if rows else y.stderr.strip()[:300]
            check(full, not (x.returncode or y.returncode) and fx == fy and fx, why)
    show = "-show_data_hash sha256 -show_entries packet=stream_index,pts_time,dts_time,duration_time,size,data_hash:chapter=start_time,end_time:chapter_tags -of csv=p=0"
    for name, (args, ext) in COPY.items():
        full = f"copy-{name}"
        if not chosen(full):
            continue
        original = run(f"{ref} {args} -c copy ref-copy.{ext}", work)
        y = run(f"{ours} {args} -c copy our-copy.{ext}", work)
        ref_info, our_info = (run(f"{ref_probe} {show} {p}-copy.{ext}", work) for p in ("ref", "our"))
        x, z = ref_info.stdout, our_info.stdout
        success = all(t.returncode == 0 for t in (original, y, ref_info, our_info))
        same = sum(1 for p, q in zip(x.splitlines(), z.splitlines()) if p == q)
        check(full, success and x == z and x, y.stderr.strip()[:300] or f"{same} of {len(x.splitlines())} packets agree")
    coded = [("h264-" + n, "libx264 " + args, "h264") for n, args in H264.items()]
    coded += [("vp8-" + n, f"libvpx {P420} {args}", "webm") for n, args in VP8.items()]
    coded += [("vp9-" + n, f"libvpx-vp9 {args}", "webm") for n, args in VP9.items()]
    for name, args, ext in coded:
        if not chosen(name):
            continue
        make = f"{ref} -f lavfi -i testsrc2=s=176x144:r=25:d=1 -c:v {args}"
        if "-lag-in-frames" in args:
            # Pictures that aren't shown need two passes.
            first = run(f"{make} -pass 1 -passlogfile {name} -f null -", work)
            if first.returncode:
                skip(name, first)
                continue
            make += f" -pass 2 -passlogfile {name}"
        r = run(f"{make} coded-{name}.{ext}", work)
        if r.returncode:
            skip(name, r)
            continue
        x = run(f"{ref} -i coded-{name}.{ext} -bitexact -f framemd5 -", work)
        y = run(f"{ours} -i coded-{name}.{ext} -bitexact -f framemd5 -", work)
        fx, fy = frames(x.stdout), frames(y.stdout)
        check(name, not (x.returncode or y.returncode) and fx == fy and fx, y.stderr.strip()[:300])
    print(f"{good} passed, {len(bad)} failed, {len(skipped)} skipped")
    sys.exit(1 if bad or not good or (a.strict and skipped) else 0)


if __name__ == "__main__":
    main()
