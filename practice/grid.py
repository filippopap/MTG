"""Free canvas: logical coordinates are pixels, snapped to a 5 px lattice."""
SNAP=5
GRID_COLS=8191
GRID_ROWS=8191
TURN_COLORS=("#163d3b","#3d293d","#263b58","#4a3825")

def valid_cell(x,y):
    if type(x) is not int or type(y) is not int or not (0<=x<GRID_COLS and 0<=y<GRID_ROWS):
        raise ValueError("Posizione di griglia non valida.")
    return snap(x),snap(y)

def snap(v):return max(0,min(8190,((int(v)+2)//SNAP)*SNAP))
def position(piece):return piece.grid_x,piece.grid_y

def free_cell(items,preferred=None,exclude=()):
    ignored=set(exclude)
    occupied={position(p) for p in items if p.uid not in ignored}
    if preferred is not None:
        x,y=valid_cell(*preferred)
        # Exact coincidence is nudged by the smallest possible amount; all
        # other overlaps are intentional free positioning, not a stack.
        if (x,y) not in occupied:return x,y
        for radius in range(SNAP,8195,SNAP):
            for dx in range(-radius,radius+1,SNAP):
                dy=radius-abs(dx)
                for yy in (y+dy,y-dy):
                    xx=x+dx
                    if 0<=xx<GRID_COLS and 0<=yy<GRID_ROWS and (xx,yy) not in occupied:return xx,yy
    else:
        for y in range(10,GRID_ROWS,245):
            for x in range(10,910,180):
                if not any(abs(x-ox)<155 and abs(y-oy)<220 for ox,oy in occupied if ox is not None and oy is not None):return x,y
        # Dense or exceptionally large boards still have room on the canvas.
        for y in range(10,GRID_ROWS,245):
            for x in range(10,GRID_COLS,180):
                if (x,y) not in occupied:return x,y
    raise ValueError("Campo di battaglia pieno.")

def identity(piece):
    c=piece.card
    if piece.token:return ("token",piece.name.casefold(),c.get("type"),c.get("pt"),c.get("oracle"),c.get("colors"))
    return ("card",c.get("oracle_id") or c.get("id") or piece.name.casefold())

def attachment_kind(piece):
    kind=piece.card.get("type","").split(" // ")[0]
    return "Aura" if "Aura" in kind.split() else "Equipaggiamento" if "Equipment" in kind.split() else ""
