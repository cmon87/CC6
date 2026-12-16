"""Conforming land triangles and deterministic RD raster sampling for R07G.
R07B source helpers remain immutable. No new ground or water values are created.
"""
import numpy as np
import shapely
import shore_mesh_r07 as legacy


def _edges(f):
    return np.sort(np.concatenate((f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]])), axis=1)


def build(land, bounds):
    v, f, info = legacy.build(land, bounds)
    q = legacy.verify(v, f, land)
    if not q['unexpected_open_edges']:
        return v, f, {**info, 't_junction_faces_repaired': 0}
    edges, counts = np.unique(_edges(f), axis=0, return_counts=True)
    open_edges = edges[counts == 1]
    lines = shapely.linestrings(v[open_edges])
    bad = open_edges[~shapely.covers(land.boundary.buffer(2e-7), lines)]
    candidates = np.unique(bad)
    points = shapely.points(v[candidates])
    tree = shapely.STRtree(points)
    split = {}
    for a, b in bad:
        start, end = v[a], v[b]
        vec = end - start
        ids = candidates[tree.query(shapely.LineString([start, end]).buffer(2e-8), predicate='intersects')]
        t = ((v[ids] - start) @ vec) / (vec @ vec)
        off = np.linalg.norm(v[ids] - start - t[:, None] * vec, axis=1)
        inside = (t > 1e-10) & (t < 1 - 1e-10) & (off <= 2e-8)
        ids, t = ids[inside], t[inside]
        if len(ids):
            split[(int(a), int(b))] = ids[np.argsort(t)].tolist()
    if not split:
        raise ValueError('open edges without a provable collinear T junction')
    out = []
    repaired = 0
    verts = v.tolist()
    for face in f:
        ring = []
        for a, b in zip(face, np.roll(face, -1)):
            ring.append(int(a))
            key = tuple(sorted((int(a), int(b))))
            ids = split.get(key, [])
            ring.extend(ids if a < b else ids[::-1])
        if len(ring) == 3:
            out.append(face.tolist())
        else:
            # Split the existing triangle only; the centroid is strictly inside it.
            centre = len(verts)
            verts.append(v[face].mean(axis=0).tolist())
            out.extend([[centre, a, b] for a, b in zip(ring, ring[1:] + ring[:1])])
            repaired += 1
    vv, ff = np.asarray(verts), np.asarray(out, dtype=np.int64)
    check = legacy.verify(vv, ff, land)
    if check['unexpected_open_edges']:
        raise ValueError('unresolved internal edges after conforming split')
    return vv, ff, {**info, 't_junction_faces_repaired': repaired}


def sample(v, ground, tr, land):
    """Use all in-radius grid samples, sorted by distance then RD east/north.
    Fixed absolute ordering eliminates equal-distance KDTree order dependence.
    A candidate must lie within the same land polygon via a covered segment.
    """
    if tr.a != .5 or tr.e != -.5 or tr.b != 0 or tr.d != 0:
        raise ValueError('R07G requires the aligned 0.5 m RD grid')
    out = np.full(len(v), np.nan)
    dist = np.full(len(v), np.nan)
    # Column ascending (east), then row ascending (north to south), fixed on RD.
    offsets = np.array([(dc, dr) for dc in range(-3, 4) for dr in range(-3, 4)])
    buf = land.buffer(2e-8)
    shapely.prepare(buf)
    for i in range(0, len(v), 2048):
        q = v[i:i + 2048]
        cc = np.floor((q[:, 0] - tr.c) / tr.a).astype(int)[:, None] + offsets[:, 0]
        rr = np.floor((q[:, 1] - tr.f) / tr.e).astype(int)[:, None] + offsets[:, 1]
        inside = (rr >= 0) & (rr < ground.shape[0]) & (cc >= 0) & (cc < ground.shape[1])
        rr = np.clip(rr, 0, ground.shape[0] - 1)
        cc = np.clip(cc, 0, ground.shape[1] - 1)
        xy = np.stack((tr.c + (cc + .5) * tr.a, tr.f + (rr + .5) * tr.e), axis=-1)
        d2 = np.sum((xy - q[:, None, :]) ** 2, axis=-1)
        valid = inside & np.isfinite(ground[rr, cc]) & (d2 <= legacy.MAX_SAMPLE ** 2)
        # Round only the ranking key, not coordinates, distances or heights.
        rank = np.where(valid, np.round(d2, 12), np.inf)
        order = np.argsort(rank, axis=1, kind='stable')
        chosen = np.zeros(len(q), dtype=bool)
        for j in range(len(offsets)):
            k = order[:, j]
            good = np.flatnonzero(~chosen & valid[np.arange(len(q)), k])
            if not len(good):
                continue
            ix = k[good]
            segments = shapely.linestrings(np.stack((q[good], xy[good, ix]), axis=1))
            good = good[shapely.covers(buf, segments)]
            ix = k[good]
            out[i + good] = ground[rr[good, ix], cc[good, ix]]
            dist[i + good] = np.sqrt(d2[good, ix])
            chosen[good] = True
            if chosen.all():
                break
    return out, dist
