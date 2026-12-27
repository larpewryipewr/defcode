# Verify the ad-hoc code signature of a thin Mach-O 64 binary: recompute every page hash.
import struct,hashlib,sys
d=open(sys.argv[1],'rb').read()
assert d[:4]==b'\xcf\xfa\xed\xfe'
n=struct.unpack_from('<I',d,16)[0]; off=32
for _ in range(n):
    cmd,size=struct.unpack_from('<II',d,off)
    if cmd==0x1d: so,ss=struct.unpack_from('<II',d,off+8); break
    off+=size
else: sys.exit("NO SIGNATURE")
magic,_,count=struct.unpack_from('>III',d,so)
for i in range(count):
    t,o=struct.unpack_from('>II',d,so+12+i*8)
    if t==0:
        cd=so+o
        _,_,_,flags,hashoff,_,_,nslots,limit,hsize,htype,_,psize=struct.unpack_from('>IIIIIIIIIBBBB',d,cd)
        page=1<<psize
        bad=sum(hashlib.sha256(d[p*page:min((p+1)*page,limit)]).digest()[:hsize]!=d[cd+hashoff+p*hsize:cd+hashoff+(p+1)*hsize] for p in range(nslots))
        print("flags",hex(flags),"pages",nslots,"bad",bad)
        if bad: sys.exit("INVALID SIGNATURE")
