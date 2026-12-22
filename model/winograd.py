"""Exact F(2,3) and F(2x2,3x3), with twofold kernel scaling per axis."""
from pathlib import Path
import json
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from .golden import golden, sample_cases, read_csv
from .grayscale import FILTERS, load_pixels

BT = np.array([[1,0,-1,0],[0,1,1,0],[0,-1,1,0],[0,1,0,-1]], np.int64)
G2 = np.array([[2,0,0],[1,1,1],[1,-1,1],[0,0,2]], np.int64)
AT = np.array([[1,1,1,0],[0,1,-1,-1]], np.int64)


def transform(image, kernel, tile):
    x, k = (np.asarray(a, dtype=np.int64) for a in (image, kernel))
    if tile:
        d = sliding_window_view(x, (4,4))[::2,::2]
        v, u = BT @ d @ BT.T, G2 @ k @ G2.T
        p = v*u
        s = AT @ p
        y = (s @ AT.T).transpose(0,2,1,3)
    else:
        d = sliding_window_view(x, (3,4))[:,::2]
        v, u = d @ BT.T, k @ G2.T
        p = v*u
        s = p.sum(axis=-2)
        y = s @ AT.T
    return dict(V=v, U=u, product=p, partial=s, scaled=y.reshape(x.shape[0]-2,-1))


def vectors(n):
    x, k = sample_cases()['random']
    for i in (-128,127):
        for j in (-128,127):
            yield f'extreme_{i}_{j}', (np.full_like(x,i), np.full_like(k,j))
    yield 'checker', (np.indices(x.shape).sum(0)%2*255-128, np.arange(9).reshape(3,3)%2*255-128)
    impulse = np.zeros_like(x)
    impulse[15,15] = 127
    yield 'impulse', (impulse,k)
    for i, tap in enumerate(np.eye(9, dtype=int)):
        yield f'tap{i}', (x,tap.reshape(3,3))
    grad = np.tile(np.arange(32)*8-128,(32,1))
    for j,g in enumerate((grad,grad.T)):
        yield f'gradient{j}', (g,np.arange(1,10).reshape(3,3))
    photo = load_pixels('examples/camera32.png')
    for name,f in FILTERS.items():
        yield 'camera_'+name, (photo,np.array(f))
    top = read_csv('examples/top_right.csv',(3,3))
    yield 'camera_top', (photo,top)
    yield 'camera_flip', (photo,top[::-1,::-1])
    rng = np.random.default_rng(42136)
    for i in range(n):
        yield f'seed42136_{i}', tuple(rng.integers(-128,128,shape,dtype=np.int8)
                                      for shape in ((32,32),(3,3)))


def test(dest):
    d = [[12,25,38,42],[31,56,78,91],[23,45,67,89],[11,22,33,44]]
    for tile in (False,True):
        a = transform(d,FILTERS['edge'],tile)
        np.testing.assert_array_equal(a['scaled'],np.array([[45,60],[12,23]])*(4 if tile else 2))
    stats = {}
    for tile, mode, div in [(False,'horizontal',2),(True,'tile',4)]:
        ranges = {}
        stats[mode] = dict(ranges=ranges,mismatch=0,max_abs_error=0,indivisible=0,frames=0)
        for name,(x,k) in (sample_cases() | dict(vectors(1000))).items():
            ref = golden(x,k)
            a = transform(x,k,tile)
            for key,t in a.items():
                lo,hi = ranges.get(key,[0,0])
                ranges[key] = [min(lo,int(t.min())), max(hi,int(t.max()))]
            raw = a['scaled']
            err = abs(raw//div-ref)
            bad = (err!=0) | (raw%div!=0)
            if bad.any():
                pos = np.argwhere(bad)[0]
                np.savez(dest/'failure.npz',name=name,pos=pos,image=x,kernel=k,ref=ref,**a)
                raise AssertionError((mode,name,pos))
            stats[mode]['frames'] += 1
    (dest/'model.json').write_text(json.dumps(stats,indent=2))
    print(stats)


if __name__ == '__main__':
    test(Path('results/winograd'))
