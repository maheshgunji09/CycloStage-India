import requests, zipfile, io
url = "https://zenodo.org/records/8015544/files/Cropped_cyclone_data.zip"
class Remote(io.RawIOBase):
    def __init__(self):
        self.s=requests.Session(); self.pos=0; self.length=5557805016
    def seek(self,offset,whence=0):
        self.pos=[0,self.pos,self.length][whence]+offset; return self.pos
    def tell(self): return self.pos
    def read(self,n=-1):
        end=self.length if n<0 else min(self.pos+n,self.length)
        if end<=self.pos: return b''
        r=self.s.get(url,headers={'Range':f'bytes={self.pos}-{end-1}'},timeout=90,stream=True)
        r.raise_for_status()
        if r.status_code!=206 or int(r.headers['Content-Range'].split()[1].split('-')[0])!=self.pos: raise ValueError(str(r.headers))
        self.pos=end
        return r.content
if __name__=='__main__':
    z=zipfile.ZipFile(Remote()); ns=z.namelist()
    print(len(ns)); print(ns[:12],ns[-12:]); print([n for n in ns if n.lower().endswith(('.csv','.txt','.xlsx','.json'))][:20])
    from pathlib import Path
    Path('incyde_index.txt').write_text('\n'.join(ns))
