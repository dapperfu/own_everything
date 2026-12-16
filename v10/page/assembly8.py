"""Folding Board assembly recipe in the exported ride pose. Distances are mm."""
from assembly_ops import Guide, NUMBERS, label
import math
import re
import numpy as np

# (10 Dec, assembly-guide:F1) the medium-strength thread locker the joints below need, named at every step that needs it (the order
# lane buys it: one line, its own); build8 names it in the notes too
LOCKER='LOCTITE 243'
LOCKER_TEXT='medium thread locker (LOCTITE 243)'
# (10 Dec, assembly-guide:F10) the thread condition every torque in this guide assumes (screws8: VDI 2230 class B friction, 0.10-0.16)
TORQUE_NOTE=('Every torque in this guide is for lightly oiled threads and head faces (a drop of light machine oil), or for the thread locker a step names, '
             'on clean dry threads, tightened within five minutes. On a nylon lock nut, add the nut\'s own running torque to the value.')


#(10 Dec, final fix round; order review assembly-guide, pre-existing) the water test's folded part as each pair of rear plates can do it: the plain plates' guide
# asked for the board 'folded and standing on its feet', which the plain plates cannot do (the page's own table: 'Stands folded by itself: No')
FOLDED_TEST=dict(frame='Do the same with the board folded and standing on its feet.',
                 plain='Do the same with the board folded and leaned against a wall, the way you will leave it standing (the plain rear plates do not stand folded by themselves).')


def variant_note(text,rear):
    """a build note in the words of one pair of rear plates (FOLDED_TEST)"""
    return text.replace(FOLDED_TEST['frame'],FOLDED_TEST['plain']) if rear=='plain' else text


def stack_of(bom):
    """(10 Dec, assembly-guide:F14) a bought part that comes as a stack of thinner ones: its layers as the order line's arrival check
    gives them ('12 + 12 + 11'), else ''"""
    try:
        import sourcing8
    except ImportError:
        return ''
    text=sourcing8.ARRIVAL.get(bom,'')
    hit=re.search(r'\((\d+(?:\.\d+)?(?: \+ \d+(?:\.\d+)?)+)\)',text)
    if hit:return hit[1]
    hit=re.search(r'is an? (\d+(?:\.\d+)?) and an? (\d+(?:\.\d+)?) stacked',text)
    return f'{hit[1]} + {hit[2]}' if hit else ''


def belt_tension():
    """(10 Dec, assembly-guide:F9, hardware:F13) the belt's installation tension and two ways to measure it, from the maker of the HTD
    profile (JLCMC, the seller of CDYA-H5M-150-750, publishes none; read 10 Dec 2026):
    Gates Light Power & Precision Drive Design Manual (gates.com/content/dam/documents-library/catalogs/light-power-and-precision-manual.pdf),
    p.65: Formula 1 Tst = 1.21 Q / d + M S^2 (lb per span; Q the driveR's torque, lb·in; d its pitch diameter, in; S the belt speed / 1000,
    ft/min); Table 7, 5M HTD 15 mm: M 0.272, Y 24.80, minimum Tst 13.5 lb; Formulas 3 and 4: a deflection of 1/64 in per inch of span at
    mid-span needs (Tst + t/L Y) / 16 to (1.1 Tst + t/L Y) / 16 lb; a used belt: 0.7 to 0.8 Tst.
    Gates 550C Sonic Tension Meter manual (gates.com/content/dam/documents-library/operating-manuals/550c-sonic-tension-meter-manual.pdf), p.10-11:
    T = 4 M W S^2 f^2 1e-9 (N; M 3.9 g/m per mm of width for PowerGrip HTD 5M, W mm, S span mm, f Hz).
    The drive is the CAD's (cad8_rear: pulleys 16T and 72T, centre distance) and the torque the design's: 80 A in the 160 KV motor, the
    current hand8 sizes the belt's pull with; the shaft load at 1.1 Tst stays under the 924 N hand8 checks the rear bearings with."""
    import cad8_rear as RE
    y0=getattr(RE,'Y0',None)
    if y0 is None:
        import cad8_base as B;y0=B.Y0
    C=math.hypot(RE.MX,RE.MY-y0);D,d=2*RE.R1,2*RE.R2
    span=math.sqrt(C*C-((D-d)/2)**2);pitch=2*C+math.pi*(D+d)/2+(D-d)**2/(4*C)
    torque=60.0/(2*math.pi*160.0)*80.0                                        # N·m: the motor at the design's 80 A (hand8's belt pull)
    rpm=160.0*42.0                                                            # its top speed on the full 10S pack
    lb,inch=4.448222,25.4
    Q=torque/0.1129848;dd=d/inch;S=dd*rpm/3820.0                              # lb·in; in; belt speed / 1000, ft/min
    Tst=max(1.21*Q/dd+0.272*S*S,13.5)*lb                                      # N per span (Formula 1, never under Table 7's minimum)
    f=lambda T:math.sqrt(T/(4*3.9*15*span*span*1e-9))
    tY=span/pitch*24.80
    wrap=math.pi-2*math.asin((D-d)/2/C)                                       # on the small pulley: both spans' pull, summed
    shaft=2*1.1*Tst*math.sin(wrap/2)
    belt=1.25*torque/(RE.R2/1000.0);limit=2*belt*math.cos(math.pi/2-math.acos((RE.R1-RE.R2)/C))          # hand8's belt load on the rear axle
    if shaft>limit:raise ValueError('belt tension %.0f N on the shaft, more than the %.0f N hand8 checks the rear bearings with' % (shaft,limit))
    return dict(span=round(span,1),Tst=round(Tst),f_lo=round(f(Tst)),f_hi=round(f(1.1*Tst)),f_used=[round(f(0.7*Tst)),round(f(0.8*Tst))],
                defl=round(span/64,1),F_lo=round((Tst/lb+tY)/16*lb,1),F_hi=round((1.1*Tst/lb+tY)/16*lb,1),shaft=round(shaft),limit=round(limit))


def assign_torques(chapters,rear,free=()):
    """(10 Dec, final fix round) each joint's checked torque (screws8) on its step BEFORE the tool checks run (assembly_fits.describe_tools), so a
    torque-specified screw that only a slim blade reaches gets the listed torque screwdriver on its long bit checked there: the same rule build8 applies
    to the compiled plan (a joint's torque at its tightening step; a motor's screws in their slots stay free)"""
    try:
        import screws8, cad8_base
    except ImportError:
        return
    T={s.key:s for s in screws8.SCREWS}
    joint_keys={h['fid']:h['sk'] for h in cad8_base.HOLES if h.get('sk') in T}
    value=lambda k:screws8.XM_T['plain' if rear=='plain' else 'mount'] if k=='xm' else T[k].torque
    for chapter in chapters:
        later={part.split('@')[0] for step in chapter['ops'] if step['mode']=='check' and 'tighten' in step['text'].lower() for part in step['context']}
        for op in chapter['ops']:
            screw=(op.get('carrier') or (op['ids'][0] if len(op['ids'])==1 else '')).split('@')[0]
            key=joint_keys.get(screw)
            if key and screw not in later and not (screw in free and op['station']=='motor unit') and not op.get('torqueNm'):          # (free: the motor's screws, adjusted later)
                op['torqueNm']=value(key)
            if op['mode']=='check' and 'tighten' in op['text'].lower() and not op.get('torqueNm'):
                values={value(joint_keys[p.split('@')[0]]) for p in op['context'] if p.split('@')[0] in joint_keys}
                if len(values)==1:op['torqueNm']=values.pop()


def slim_tool(af,torque):
    """(10 Dec, final fix round) the listed torque screwdriver and long bit for a screw only a slim blade reaches, in words ('the MC 5 on the 3 mm × 152 mm
    bit'), else ''"""
    try:
        from assembly_fits import long_bit_tool
        bit,driver=long_bit_tool(af,torque) or (None,None)
    except ImportError:
        return ''
    return f"the {driver['name'].replace('Proxxon MicroClick ','')} torque screwdriver on the {af:g} mm × {bit['length']:g} mm hex bit" if bit else ''


def cut_lengths(kit='mine'):
    """(10 Dec, final fix round) the kit's wire cut list as {wire: row} (out/wiring/<kit>/result.json), so the guide's words carry its numbers, never typed
    ones (the chapter's '210 mm' for W12 outlived the re-laid bay's 195)"""
    import wiring_guide
    result=wiring_guide.load(wiring_guide.V10/'out'/'wiring'/kit) or {}
    return {row.get('id'):row for row in result.get('cut_list',[])}


# (10 Dec, final fix round, D9) the HD75's USB port is a USB-C on its motor-lead end (the face opposite its battery lead's exit),
# a little above one of the three phase leads. The CAD lane shows the reach: its result is cad8_bay.HD75_USB (a dict: 'room', the free depth in front of the
# port, mm, and 'plug', the USB-C plug that fits, e.g. 'a right-angle USB-C plug'); until it is merged the guide keeps a short bench check (USB_BENCH) instead
USB_PORT=('the HD75\'s USB-C port, on its motor-lead end (the face its three phase leads leave from, opposite its battery lead), just above the phase leads')


def usb_fit():
    """the CAD lane's reach result for the HD75's USB-C port (cad8_bay.HD75_USB), or None while it is not merged"""
    try:
        import cad8_bay as BAY
    except ImportError:
        return None
    usb=getattr(BAY,'HD75_USB',None)
    return usb if isinstance(usb,dict) and usb.get('room') else None


def usb_room(check,parts):
    """(the bulkhead's distance, the nearest motor lead's distance) in front of the HD75's motor-lead end in the model, mm: the parts in front of that face
    within its outline (its own leads, which leave the face, left out); None without the parts"""
    try:
        V=check.meshes[parts['vesc']['id']][0];lo,hi=V.min(axis=0),V.max(axis=0)
    except KeyError:
        return None
    gaps={}
    for k,p in parts.items():
        if k=='vesc' or p['id'] not in check.meshes:continue
        P=check.meshes[p['id']][0]
        P=P[(P[:,1]>lo[1])&(P[:,1]<hi[1])&(P[:,2]>lo[2])&(P[:,2]<hi[2])&(P[:,0]<lo[0]+.5)]
        if len(P):gaps[k]=float(lo[0]-P[:,0].max())
    leads=[d for k,d in gaps.items() if d>.5 and k.startswith('w_')]
    # (11 Dec; D9: the cue said 'the motor leads 5 mm or more' while the HD75's own phase leads leave that face just under the port) its own leads, which start at the face,
    #   are counted too: the third figure is how many of them leave it (0 mm in front of it)
    own=sorted(k for k,d in gaps.items() if d<=.5 and k.startswith('w_'))
    return (round(gaps['bulk_r'],1),round(min(leads),1),len(own)) if 'bulk_r' in gaps and leads else None


def usb_words(room=None):
    """(10 Dec, final fix round, D9) the VESC Tool step's words and, while the CAD lane's reach is not merged, the bench check's: where the USB-C goes, and
    what reaches it. room: usb_room()'s figures for the bench check"""
    fit=usb_fit()
    if fit:
        return (f"Plug a USB-C lead into {USB_PORT}: {fit['room']:g} mm stay free in front of it, so {fit.get('plug','a right-angle USB-C plug')} reaches it.",'')
    # (integration, 11 Dec; D9: the step holds until the port is measured) the CAD lane placed the port from a description (cad8_bay.HD75_USB, est=True) and swept a
    #   right-angle plug over it: at every place its body met the phase leads (usb_probe, final fix round). So the bench check is the hold point, not a choice of plug alone
    try:
        import cad8_bay as BAY
        est=bool((getattr(BAY,'HD75_USB',None) or {}).get('est'))
    except ImportError:
        est=False
    # (11 Dec; D9) one consistent order: measure, have the box re-checked, and only then buy a right-angle lead (it said 'try a right-angle lead' before 'even a right-angle
    #   plug's body meets the phase leads', and the printed card carried neither); the HD75's own leads under the port are named
    room_words=((f'In the box the bulkhead is {room[0]:.0f} mm in front of that face and the motor\'s leads pass {room[1]:.0f} mm or more in front of it'
                 +(f'; the HD75\'s own {room[2]} leads (its phases and its sensor cable) leave that face just under the port' if len(room)>2 and room[2] else '')+'. ')
                if room else 'In the box the bulkhead and the motor leads are close in front of that face. ')
    bench=('Bench check, before the HD75 goes in (a hold point for chapter 23): plug your USB-C lead into '+USB_PORT+'; measure how far the plug and its lead\'s first bend stand out '
           'from that face, and where the port sits on it (across the face, and up from the HD75\'s base). '+room_words
           +('The port\'s place in the CAD is an estimate from a description, and there even a right-angle plug\'s body meets the phase leads: so stop before the HD75 goes in and '
             'have the box checked again with your figures; buy a right-angle USB-C lead (the tools list names one) only if that check shows it clears.' if est else
             'If your plug stands out more than the room at the port, try a right-angle USB-C lead, its lead turned along the face (the tools list names one); if none clears, stop '
             'before the HD75 goes in and have the box checked again with your figures.'))
    return (f'Plug a USB-C lead into {USB_PORT} (the plug the bench check in the electronics chapter chose).',bench)


def pad_hold():
    """(11 Dec; D5's new problem) the HD75's squeezed thermal pad pushes it off the side plate: t-Global's TG-A3500 data sheet (V17; its test samples 1.0 mm thick, so for this 6 mm pad an upper estimate) gives 10 psi at 30 % deflection, 30 at 42 %,
    so about 15 psi at the 33 % the CAD squeezes it, about 59 N over its 574 mm2, while the personal kit's two strips (make unknown) hold roughly 43 to 87 N. With the battery in, its side foam
    presses the HD75 back (about 22 N); with the battery out, nothing does. A HD75 that creeps off its strips moves its lid into the lane where the bullet pairs keep only their
    cables8 gap to the battery. So the guide measures it, after a day, before the bay is wired: (the step's words, its HOLD line), or None without the CAD's figures"""
    try:
        import cad8_bay as BAY,sourcing8 as S8,json,os
    except ImportError:
        return None
    lid=float(BAY.HD75_STANDOFF)+float(BAY.VESC['T'])
    gap=None
    try:
        d=json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','out','cables8.json')))
        gap=min((c[0] for w in d['kits']['yours'] if w['id'].startswith('w_bul') for c in w.get('closest',[]) if c[1]=='battery'),default=None)
    except (OSError,ValueError,KeyError):
        pass
    alt=S8.HD75PAD_SHEETS.get(5.0)
    words=(f'Leave the HD75 on its strips and its pad for 24 hours with the battery out, then measure how far its lid stands off the side plate beside its front end (the caliper\'s '
           f'depth rod from the lid\'s edge to the plate): at most {lid:.1f} mm ({BAY.VESC["T"]:g} for the HD75, {BAY.HD75_STANDOFF:g} for its strips). The squeezed pad pushes the HD75 '
           f'off the plate (up to about 59 N by its maker\'s figures, measured on 1 mm samples: about what two strips hold) and nothing presses it back until the battery is in'
           +(f': each 0.1 mm over comes off the {gap:.1f} mm the bullet pairs on its lid keep to the battery.' if gap else '.')
           +(f' Over it: press the strips home again and repeat; if it creeps again, cut the pad from a 5.0 mm sheet instead (t-Global {alt[0]}, DigiKey {alt[1]}: '
             f'squeezed 20 % at {BAY.HD75_STANDOFF:g} mm, it pushes far less) or hold the HD75 as the design decides, before any wire goes in.' if alt else ' Over it: stop before any wire goes in.'))
    return words,f'24 h, battery out: the HD75\'s lid at most {lid:.1f} mm off the side plate, else it creeps off its strips.'


def tool_reach(af,torque):
    """(10 Dec, final fix round) how far the listed torque screwdriver on its long bit reaches from the screw's head (the bit, less what goes into the adapter,
    the adapter and the screwdriver), mm, else None"""
    try:
        from assembly_fits import long_bit_tool
        bit,driver=long_bit_tool(af,torque) or (None,None)
    except ImportError:
        return None
    return round(bit['length']-driver['insert']+driver['adapter']+driver['length']) if bit else None


def key_tip_max():
    """(integration, 11 Dec; fasteners F15c, the CAD lane's seats) how far the latch key's two M5 × 14 tips may stand past their pressed-in nuts, mm: the worst legal
    screw in the CAD's seats (cad8_latch KEY['csk'] across at the face, ±0.3), with the smallest DIN 7991 head (9.64; it sinks half the difference deeper in a 90° seat)
    and the screw's length tolerance (js15, +0.35). 10.3 seats: 0.8 (the CAD lane's probe: 0.17 mm left to the printed finger cup with its groove 1.0 mm deep; since 11 Dec the groove is
    cad8_latch CUP['groove'], 1.8, so about 1.0 mm is left at this tip); the 10.8 seats until 10 Dec allowed 1.08"""
    import cad8_latch as LA
    return round((LA.KEY['csk'] + 0.3 - 9.64) / 2.0 + 0.35, 1)


def pin_drop():
    """(10 Dec, final fix round) how far the steering pin hangs below the vise's jaw tops while its bolt is tightened (the disc held level with them): the
    disc's thickness and the pin's length, from the model (cad8_front: the disc from the crown's back face to the pin's foot, the pin to its end)"""
    import cad8_front as FR
    return round(FR.YK['pin_t'][1]-FR.T_CR[1],1)


def pin_beside():
    """(11 Dec; the vise fix's new problem: the listed vise's depth under its jaws is not published, Hornbach gives only its height, 130 mm, read 11 Dec 2026) what to
    do when the vise's slide sits closer under the jaws than the pin hangs: the disc clamped near one end of the jaws, overhanging it. Parallel jaws press a round
    disc at the two ends of its diameter square to them, so the clamp and its radius (the disc's, 26.5) stay the same; the pin's side then lies within the disc's
    radius plus the pin's of the jaws' end, beside the slide. The words for the step, the workshop text and the tools list"""
    import cad8_front as FR
    r_pin=FR.YK['pin']/2.0;inset=10.0          # (the centre 10 mm in from the steel jaws' end: the 2 mm soft jaws still bear on steel behind the contact)
    return (f'If the vise\'s slide (the bar under its moving jaw) is less than {pin_drop():g} mm below the jaw tops, clamp the disc near one end of the jaws instead, '
            f'overhanging that end, its centre about {inset:g} mm in from the jaws\' end: the jaws still press on its edge at the ends of the diameter square to them '
            f'(the same clamp), and the pin hangs within {inset+r_pin:g} mm of that end, beside the slide. Check by hand that the pin hangs free before you tighten.')


def checked_torque(*names):
    """(10 Dec) the torque screws8 gives a joint, found by its key or by words of its description, else None"""
    try:
        import screws8
    except ImportError:
        return None
    for s in screws8.SCREWS:
        if s.key in names or any(len(n)>6 and n in s.what.lower() for n in names):
            return s.torque
    return None


def sequence(parts, kit, rear, notes, check):
    g=Guide(parts,dict(kit=kit,rear=rear),check)
    add,joint,note=g.add,g.joint,g.note
    def tighten(keys,text,torque=None,locker=False,action=None,cue=None):
        """(10 Dec) a tightening step of its own (assembly-guide:F1, F4, F5, F7): its torque chip and its thread locker print with it; build8
        moves a checked joint's torque from the screws' first fit to this step"""
        g.note(text,keys,cue=cue)
        op=g.chapters[-1]['ops'][-1]
        if torque:op['torqueNm']=torque
        if locker:op['locker']=LOCKER
        if action:op['action']=action
        return op
    def torque_on(first,value,locker=False):
        """(10 Dec, assembly-guide:F7) a small joint's ordinary torque (no riding load: not in screws8) on the fastening steps added since op number first"""
        for op in g.chapters[-1]['ops'][first:]:
            if op['ids'] and g.kind(op['ids'][0].split('@')[0]) in ('shcs','bhcs','bhcsf','fhcs','hbolt','hnut','nyloc','fnut'):
                op['torqueNm']=value
                if locker:op['locker']=LOCKER
    BT=belt_tension()
    from fnmatch import fnmatchcase
    def has(pattern):return any(fnmatchcase(k,pattern) for k in g.parts)
    left,right=(0,0,-1),(0,0,1)
    up,down=(0,1,0),(0,-1,0)
    front,back=(1,0,0),(-1,0,0)
    face=(.882948,-.469472,0)
    behind=tuple(-x for x in face)
    def chapter(title,*refs): g.chapter(title,[variant_note(notes[i],rear) for i in refs])
    def number(n): return NUMBERS.get(n,str(n))
    def length(k):
        import re
        hit=re.search(r'x(\d+(?:\.\d+)?)',g.parts[k].get('proto',''));return hit[1] if hit else ''
    # Every fastener below is found by the parts it joins (the model's joint data), never by its id (9 Dec: the M5 -> M4 deck change).
    def brackets(numbers):
        # (9 Dec) Each deck bracket's side screw, washer and locknut go on while its rail is still loose on the bench: once the
        # rails are in the frame, the locknuts inside them cannot be reached by any socket or spanner. All angles first, then the
        # screws, washers and nuts together, so each shows once.
        for i in numbers:
            key='clip_'+str(i)
            axis=right if g.parts[key]['cg'][2]>0 else left
            add(key,'Hold the Motedis ALUBR20 angle against the outside of the rail, under the deck line. Align its round side hole with the rail hole.',axis,g.parts[key]['allow'][0],cue='Bracket outside the rail. Align the side hole.')
        joint([k for i in numbers for k in g.fasteners('clip_'+str(i),'rail_*')],'the deck brackets and rail')
    cross=g.fasteners('rail_rl','rail_rr','dsp_*')                       # the long rear cross bolts
    cross_stack={k:g.stack(k) for k in cross}
    head_n=len(cross_stack[cross[0]]['head']);far_n=len(cross_stack[cross[0]]['far'])

    chapter('Lay out the drive and frame parts',0)
    g.inspect(cross[0],f'Set aside {number(len(cross))} {label(g.parts[cross[0]])}s for the rear cross plates. The {length(cross[0])} mm runs from beneath the head to the tip.')
    g.inspect(cross_stack[cross[0]]['head'][0],f'Set aside {number(len(cross)*(head_n+far_n))} matching {label(g.parts[cross_stack[cross[0]]["head"][0]])}s. Slide {number(head_n)} onto each bolt under its head'+(f'; the {"fourth" if head_n==3 else "last"} goes under the right-side nut.' if far_n else '.'))
    g.inspect(cross_stack[cross[0]]['nuts'][0],f'Set aside {number(len(cross))} {label(g.parts[cross_stack[cross[0]]["nuts"][0]])}s for the cross bolts. Each goes on the outside of the right rail.')
    g.inspect('mplate','Prepare three removable M6 guide studs, bench blocks and a removable wheel arbor. The PDF includes the full-size motor-plate and axle locating template.')
    g.inspect('drv','Identify the left drive plate by its motor mounting holes. Set out two blocks for supporting the left rail and the bolt heads.')

    chapter('Fit the guard to the drive plate',2)
    g.station='drive carrier'
    add('drv','Support the drive plate flat on the bench, inside face up. Keep all five guard threads and the mounting face accessible.',cue='Drive plate flat, inside face up.')
    add('bguard','Lower the guard onto the inside face of the drive plate, floor below the belt line. Support it until two screws catch.',right,'drv',72,cue='Guard floor below the belt. Hold until two screws catch.')
    n0=len(g.chapters[-1]['ops'])
    joint(g.fasteners('bguard','drv'),'the belt guard and drive plate',tools=True)
    torque_on(n0,6.0)
    chapter('Prepare the motor and pulley',2)
    g.station='motor unit'
    add('mplate','Support the motor plate on two blocks with its shaft opening clear and both faces accessible.',cue='Support the motor plate on two blocks. Keep both faces clear.')
    add('motor','Pass the motor shaft through the open plate. Point the lead exit down and forward. Hold the motor and plate together.',right,'mplate',58,cue='Motor leads down and forward. Hold motor against plate.')
    motor_screws=g.fasteners('mplate','motor')
    # (integration, 10 Dec; order review fasteners:F3, the CAD lane's handoff) the M4 x 16 take 6.2 mm of the motor's own thread: measure it first; each head on a hardened
    # washer on a large washer that spans the slot
    # (10 Dec, final fix round; fasteners: the motor step) the same words as the order line (sourcing8 'shcs M4x16': 'at least 6.7 mm of thread'): a hole drilled
    # 6.7 mm deep has less thread than the 6.2 mm the screw takes; and the two washers by kind
    note('First measure the full thread of your motor\'s M4 holes: turn an M4 screw in by hand until it stops and measure how far it went (the caliper\'s depth rod): at least 6.7 mm of thread. '
         'Under each M4 × 16 screw head goes a hardened M4 washer (ISO 7089, Ø9), and under that a large M4 washer (DIN 9021, Ø12) that spans the slot. '
         'If the thread is shorter, stop: the screws would bottom out, and their length must be checked again for your motor.','motor mplate',
         cue='Motor\'s M4 holes: at least 6.7 mm of full thread (a screw turned in by hand). Under each head: the hardened M4 washer (Ø9), then the large DIN 9021 washer (Ø12).')
    g.chapters[-1]['ops'][-1]['action']='Measure the motor\'s M4 holes'
    joint(motor_screws,'the motor mounting slots',tools=True)
    add('mpulley','Fit the small pulley from the exposed shaft tip. Set its axial position to the wheel pulley belt line and secure the original pulley retainer. Keep the four adjustment screws snug enough to hold position.',left,'motor mplate',46,cue='Align pulley teeth with the wheel pulley. Secure the retainer. Leave motor adjustable.')
    chapter('Set belt tension on the open bench')
    wheel=g.keys('rtyre rrim rbearings wpulley pbolt axr_spacer')
    add('rtyre rrim rbearings wpulley pbolt axr_spacer','Use the two full-size fixture sheets at the end of the PDF. Pin the motor plate at its three mounting centres. Support the assembled wheel on a removable arbor through both bearings. Line up the pulley tooth midplanes.',near='mplate mpulley',group=True,manual='alignment',cue='Pin the plate at three points. Support both wheel bearings on the arbor. Align pulleys.')
    fixture=g.chapters[-1]['ops'][-1]
    fixture['action']='Locate the wheel and motor plate on the fixture'
    def xy(key):
        return [round(float(v),3) for v in g.parts[key]['m'][3::4][:2]]
    posts=g.fasteners('mplate','drv','mpost_*')
    fixture['fixture']=dict(axle=xy('axr'),posts=[xy(k) for k in posts],sockets=[xy(k) for k in motor_screws])
    fixture_top=min(float(g.check.bounds[g.parts[k]['id']][2]) for k in wheel+g.keys('motor mpulley mplate'))-8
    fixture['fixture'].update(topZ=fixture_top,thickness=12.,plateStand=round(float(g.check.bounds[g.parts['mplate']['id']][2])-fixture_top,2),
                              bearingStand=round(float(g.check.bounds[g.parts['rbearings']['id']][2])-fixture_top,2))
    reach=tool_reach(3,3.0)          # (10 Dec, final fix round) the torque screwdriver on its long bit comes up through the panel's ports: the room it needs under the heads
    if reach:fixture['fixture']['toolReach']=reach
    # (10 Dec, assembly-guide:F9) the tension and how to measure it: Gates' HTD 5M data on this drive (belt_tension)
    ring=f"{BT['f_lo']}-{BT['f_hi']} Hz"
    add('belt',f"Fit the actual belt over both pulleys. Move the motor in its slots until the free span, plucked at its middle, rings at {ring} "
               f"(a phone app that shows a sound's frequency; {BT['Tst']} N in each span, Gates' value for a 15 mm HTD 5M belt on this drive), "
               f"or until {BT['F_lo']:g} to {BT['F_hi']:g} N pressed on the middle of the {BT['span']:g} mm span moves it {BT['defl']:g} mm. Hold that setting while tightening.",
        near='mpulley wpulley mplate',manual='flex',cue=f"Slide the motor until the span rings at {ring} ({BT['F_lo']:g}-{BT['F_hi']:g} N: {BT['defl']:g} mm).")
    size=label(g.parts[motor_screws[0]]).split(' ')[0]
    # (10 Dec, final fix round; assembly-guide:F8) the listed torque tool its access check clears there: only a slim blade passes the belt and the pulley
    tool=slim_tool(3,3.0)
    tension=g.op([], f'Reach through the {number(len(motor_screws))} open tool ports on the fixture{" with " + tool if tool else ""}. Tighten the {number(len(motor_screws))} {size} motor screws progressively to 3 N·m. Turn the wheel and recheck the tension ({ring}) and the tracking before releasing the fixture.',near=motor_screws+g.keys('mplate motor mpulley belt wpulley'),manual='check',
                 cue=f'Tighten through all {number(len(motor_screws))} ports to 3 N·m{" (" + tool + ")" if tool else ""}. Turn the wheel; recheck {ring}.')
    tension['action']=f'Tighten the {number(len(motor_screws))} motor screws on the bench'
    tension['torqueNm']=3.0          # (10 Dec, assembly-guide:F7: the 3 N·m was in the text only)
    g.tools(tension,motor_screws,final=True)
    fixture['fixture']['tension']=BT
    tension['toolRequest']['fixture']=fixture['fixture']
    g.station='belt tray'
    g.op(['belt'],'Support the wheel and withdraw the temporary arbor. Bring the wheel toward the motor to slacken the belt. Lift the belt off both pulleys and set it aside; leave the motor screws tight.',near='mpulley wpulley',manual='remove',transfer=True,cue='Withdraw arbor. Move wheel inward. Lift off slack belt.')
    g.station='rear wheel'
    g.op(wheel,'Lift the released wheel off the fixture and set it on the wheel stand with the two bearings accessible.',right,'mplate',60,manual='remove',transfer=True,cue='Set the wheel on its stand, bearings accessible.')
    chapter('Join the motor unit to the drive plate',2)
    g.station='drive carrier'
    post_stack=stack_of(g.parts[g.keys('mpost_*')[0]].get('bom',''))          # (10 Dec, assembly-guide:F14) each 35 mm sleeve comes as a stack
    posts_are=f'35 mm spacer stacks (each {post_stack} mm, three precision spacers)' if post_stack else '35 mm sleeves'
    # (10 Dec, final fix round; order review hardware:F11) a guide stud in EVERY hole: each post is three loose spacers, and a stack with no stud stood
    # unguided under the lowered plate (the tools list cuts three studs for this). Then one stud at a time gives way to its screw
    add('mpost_*',f'Keep the drive plate horizontal, inside face up. Screw a removable M6 guide stud into each of the three threaded holes, then thread the three {posts_are} over the studs.',right,'drv',48,True,
        cue=f"Inside face up. A guide stud in each hole; stack {post_stack + ' mm' if post_stack else '35 mm'} over each stud.")
    g.transfer('motor unit','Lift the motor and plate off the fixture together. Lower the prepared unit over the three guide studs, onto the three spacer stacks. Check all three stacks are seated; keep the unit supported.',right,'drv mpost_* bguard',105,cue='Lower over all three studs. Support the plate on all three stacks.')
    for n,sleeve in enumerate(g.keys('mpost_*'),1):
        prefix='Unscrew just this guide stud (the other two keep the plate and its stacks in line). Fit'
        screw=g.fasteners(sleeve)[0]
        g.loaded(screw,g.stack(screw)['head'],prefix+' the permanent screw through the plate and sleeve into the drive plate. Start it by hand.',near=f'mplate {sleeve} drv')
        g.tools(g.chapters[-1]['ops'][-1],[screw])
    post_tool=slim_tool(5,checked_torque('post'))          # (10 Dec, final fix round) where the motor leaves only a slim blade's room (the tool row shows which screw)
    note(f'Tighten the {number(len(posts))} motor-plate fasteners to the mounting torque in the build notes{f"; where the motor leaves no room for a bit holder, with {post_tool}" if post_tool else ""}. The {number(len(motor_screws))} motor adjustment screws stay at their bench setting.',g.keys('mplate')+posts,
         cue=f'Tighten the {number(len(posts))} posts{f" (beside the motor: {post_tool})" if post_tool else ""}. Keep the motor adjustment fixed.')
    chapter('Build the rear frame',1)
    for rail,side,first in (('rail_rl','left',1),('rail_rr','right',2)):
        g.station=side+' rear rail'
        add(rail,f'Lay the {side} rear rail on the bench, outside face up, ready for its three deck brackets.')
        brackets(range(first,7,2))
    g.station='board'
    g.transfer('left rear rail','Lay the left rear rail outside face down on bench blocks placed clear of its deck brackets. Leave room underneath both M12 holes. Support each bolt head as it comes through so the shanks stay upright.',cue='Left rail on blocks clear of the brackets. Support both bolt heads.')
    for bolt in cross:
        g.loaded(bolt,cross_stack[bolt]['head'],'Feed the loaded bolt through the left rail from underneath. Rest its head on a block before releasing it.',near='rail_rl',travel=float(length(bolt) or 220)+28)
    shanks=' '.join(cross)
    for k,target,distance in [('dsp_1','left rail',212),('dsp_2','first spacer',202)]:
        add(k,'Lower the spacer over BOTH projecting bolt shanks until it rests on the '+target+'. The two bolts locate it while the stack is open.',right,shanks,distance)
    g.transfer('drive carrier','Support the prepared drive unit by its plate. Lower the plate over the same two bolt shanks onto the spacers. Keep both bolt heads supported.',right,shanks+' dsp_2',195,cue='Lower the drive unit over both bolts. Support both heads.')
    add('xa_[123]','Seat the narrow tab in its drive-plate slot. Keep the cross plates upright with a block until the right plate captures their tabs.',right,'drv',48,cue='Narrow tab first. Hold the plates upright with a block.')
    add('xa_4','Seat the necked cross plate in the remaining drive-plate slot with its wide tab pointing up.',right,'drv',48,cue='Narrow tab in the slot. Wide tab up.')
    add('rplt','Lower the right plate over both shanks and engage all four wide tabs. Check that the plate rests squarely on all four shoulders.',right,shanks+' xa_*',88,cue='Engage all four tabs. Seat the plate on all four shoulders.')
    add('xb_*','Stand each short cross plate in its matching right-plate slot, wide tab first. Hold the row with a block until the inner spacer is seated.',right,'rplt',28,cue='Wide tabs first. Block the plates upright.')
    add('dsp_3','Lower the inner spacer over both bolts and engage the four exposed tabs. Remove the support block once the tabs are captured.',right,shanks+' xb_*',57,cue='Engage all four tabs before removing the block.')
    add('dsp_4','Slide the outer spacer down the same two bolts onto the supported inner spacer.',right,shanks+' dsp_3',48,cue='Slide over both bolts onto the inner spacer.')
    g.transfer('right rear rail','Lower the right rail, with its deck brackets, onto both bolts. Leave the rig supported until both nuts have started.',right,shanks+' dsp_4',37,cue='Leave the blocks in place until both nuts engage.')
    for bolt in cross:
        for washer in cross_stack[bolt]['far']:
            add(washer,f'Slip one {label(g.parts[washer])} down the exposed shank until it rests on the right rail.',right,'rail_rr '+bolt,cue='Slide washer over the bolt onto the rail.')
    for bolt in cross:
        washers=cross_stack[bolt]['far'];nut=cross_stack[bolt]['nuts'][0]
        add(nut,f'Put {LOCKER_TEXT} on the bolt\'s thread. Start the {label(g.parts[nut])} on the exposed bolt and hold its head while turning the nut.',right,' '.join(['rail_rr',bolt,*washers]),cue=f'{LOCKER} on the thread. Hold the bolt head while starting the nut.')
        g.chapters[-1]['ops'][-1]['locker']=LOCKER
    torques=re.findall(r'([\d.]+) N·m',notes[1])
    torque=torques[-1] if rear=='plain' else torques[0]
    note(f'Tighten the {number(len(cross))} {label(g.parts[cross_stack[cross[0]]["nuts"][0]]).split(" ")[0]} nuts alternately to {torque} N·m within five minutes of the thread locker. Remove the supports only after both rails are clamped.',cross+[cross_stack[b]['nuts'][0] for b in cross],cue='Alternate nuts within 5 minutes. Remove blocks after both rails clamp.')
    g.chapters[-1]['ops'][-1]['locker']=LOCKER

    chapter('Fit the rear wheel and belt',2)
    g.op([],'Pass the slack belt through the open wheel bay, inside the guard. Loop it over the small pulley and keep the wheel end open. The taut belt geometry is shown after the axle is in.',near='mpulley bguard',manual='route',cue='Loop slack belt over the motor pulley, inside the guard. Leave wheel end open.')
    g.station='rear wheel'
    add('axr_s_r','Slip a temporary 10 mm alignment rod through the wheel bearings. Slide the short sleeve over the rod against the right bearing. Keep it on the rod.',right,'rbearings',cue='Pass a 10 mm pilot through both bearings. Add the short sleeve.')
    add('axr_shim','Slip the thin shim onto the rod on the pulley side. Keep the rod through both bearings.',left,'rbearings',cue='Slide the shim onto the pilot, pulley side.')
    long_stack=stack_of(g.parts['axr_s_l'].get('bom',''))          # (10 Dec, assembly-guide:F14) the long sleeve comes as a stack of three
    add('axr_s_l',f"Slide the long sleeve over the rod on the pulley side{f': it is a stack of three precision spacers, {long_stack} mm, slid on one after the other' if long_stack else ''}. Keep both sleeve ends supported as you lift the wheel.",left,'axr_shim',
        cue=f"Add the long sleeve{f' ({long_stack} mm stack)' if long_stack else ''}. Support both ends of the pilot.")
    g.station='board'
    g.transfer('rear wheel','Slip the waiting belt loop over the wheel pulley as you raise the supported wheel between the plates. Align the temporary rod with the axle holes.',down,'drv rplt',130,cue='Loop belt over wheel pulley. Align pilot with axle holes.')
    joint('axr','the right countersink, short sleeve, rear hub, shim, long sleeve and drive plate, pushing the temporary rod out ahead of the axle')
    g.op(['belt'],f'Seat the belt teeth fully on both pulleys. Turn the wheel by hand and check tracking, guard clearance and tension: the free span, plucked at its middle, rings at {ring}. If it does not, return the unit to the open fixture for adjustment before use.',near='wpulley mpulley bguard',manual='flex',transfer=True,cue=f'Turn wheel by hand. Check tracking, guard clearance and tension: {ring}. Adjust on fixture.')

    chapter('Build the steering fork',5)
    g.station='fork'
    add('st_base','Support the steering-pin base with the central bolt hole accessible.')
    add('st_pin','Stand the steering pin on the base, threaded end facing the central hole.',behind,'st_base')
    add('st_pw','Put the hardened M12 washer on the opposite face of the base.',face,'st_base')
    pin_bolt=g.fasteners('st_base','st_pin')
    joint(pin_bolt,'the steering-pin base and pin')
    # (10 Dec, final fix round; order review assembly-guide:F5, fasteners:F4) ONE set-up, the one hand8 checks: the base disc held by its round edge in the
    # soft jaws (5.4 kN of clamp for the full torque at r 26.5), the pin hanging free below it, its dry end face holding it against the thread's drag
    # (FS 1.63). Until 10 Dec this step clamped the pin instead (about 14 kN on its Ø20 ground surface, more than a hand-closed vise gives) and said the
    # opposite of hand8 in the same sentence; the tools list said 'the pin standing up', which puts the bolt's head down between the jaws
    drop=pin_drop()
    tighten(pin_bolt+g.keys('st_pin st_base'),f'Lay the two aluminium soft jaws over the vise\'s jaws. Clamp the base disc by its round edge between them, its top face level with their tops, '
            f'the pin hanging down between the jaws (it reaches {drop:g} mm below their tops: the vise must be open that deep under its jaws) and the bolt\'s head with its washer up. '
            f'{pin_beside()} Close the vise firmly by hand. '
            f'Keep the pin\'s end face and the disc dry and clean (no oil, no thread locker there): their friction holds the pin while the bolt turns. '
            f'Put {LOCKER_TEXT} on the bolt\'s thread only and tighten it from above to the torque shown with the torque wrench. Nothing touches the pin\'s ground surface.',
            locker=True,action='Hold the disc in the vise, the pin hanging down; thread-lock and tighten its bolt',
            cue=f'Disc by its edge in the soft jaws, level with their tops; pin hanging down, head up; end face dry. {LOCKER} on the thread only; tighten from above.')
    add('crown','Present the crown to the completed pin base and align its two fixing holes.',face,'st_base')
    crown_screws=g.fasteners('crown','st_base')
    joint(crown_screws,'the crown and steering-pin base')
    tighten(crown_screws+[n for k in crown_screws for n in g.stack(k)['nuts']],f'Put {LOCKER_TEXT} on both screws\' threads. Hold each countersunk head with the hex key and tighten its nut to the torque shown.',
            locker=True,action='Thread-lock and tighten the two crown screws',cue=f'{LOCKER} on both threads. Hold the heads; tighten the nuts.')
    for s,axis in [('l',left),('r',right)]:
        add('leg_'+s,'Seat the fork leg against the crown with its axle countersink oriented as shown.',face,'crown')
        joint(g.fasteners('leg_'+s,'crown'),'the fork leg and crown',tee=axis)

    add('sp_out','Lay the thin outer spacer ring against the crown. Align the six bolt holes.',behind,'crown')
    add('brg_o brg_i','Seat the complete crossed-roller bearing against the spacer. Keep its two rings together.',behind,'sp_out',35,True,cue='Keep both bearing rings together.')
    joint(g.fasteners('brg_o','crown'),'the outer bearing ring and crown')
    note('Tighten the six outer-ring screws in two crosswise passes to the torque in the build notes.','brg_o',cue='Tighten crosswise in two passes.')

    chapter('Build the sliding carriage',6)
    # (9 Dec) Each carriage stop goes on its loose web: once the webs are joined, the second coaxial stop is blocked.
    stops={s:g.fasteners('web_'+s,'rail_fl rail_fr') for s in ('l','r')}
    g.station='right web'
    add('web_r','Lay the right web on the bench, inside face up.')
    joint(stops['r'],'the right carriage stop hole')
    # (10 Dec, assembly-guide:F13 g, F7, F1) the stops go on here, on the loose webs: their torque and thread locker at their own step (the chapter 11
    # note gave both, the steps neither)
    stop_nuts=lambda s:[n for k in stops[s] for n in g.stack(k)['nuts']]
    tighten(stops['r']+stop_nuts('r'),f'Put {LOCKER_TEXT} on the stop screw\'s thread and tighten its nut to 7 N·m, the head held with the hex key. No screw tip may stick out past the nut.',
            7.0,True,'Thread-lock and tighten the right stop',cue=f'{LOCKER}; 7 N·m. No tip past the nut.')
    g.station='carriage'
    add('P0','Support the carriage front plate. Keep its top edge accessible for the side-plate feet.')
    g.station='rib and webs'
    add('web_l','Stand the left web on the bench with its rib slot accessible from the right.')
    joint(stops['l'],'the left carriage stop hole')
    if len(g.stack(stops['l'][0])['nuts'])>1:
        tighten(stops['l']+stop_nuts('l'),f'Put {LOCKER_TEXT} on the stop screw\'s thread. Tighten the first nut to 7 N·m, the head held with the hex key; then turn the second nut round and tighten it against the first. No screw tip may stick out.',
                7.0,True,'Thread-lock the left stop; lock the second nut against the first',cue=f'{LOCKER}; first nut 7 N·m, the second against it.')
    else:
        tighten(stops['l']+stop_nuts('l'),f'Put {LOCKER_TEXT} on the stop screw\'s thread and tighten its nut to 7 N·m. No screw tip may stick out past the nut.',7.0,True,'Thread-lock and tighten the left stop')
    add('rib','Insert the left rib tab into the left web from the open right side.',right,'web_l')
    joint(g.fasteners('web_l','rib'),'the left carriage web and rib',tee=behind)
    g.transfer('right web','Slide the right web in from the right, engaging the projecting tab in its rib slot.',right,'rib')
    joint(g.fasteners('web_r','rib'),'the right carriage web and rib',tee=behind)
    g.station='carriage'
    g.transfer('rib and webs','Bring both web feet up to the front plate together. Seat the locating tabs and keep both feet against its top edge.',behind,'P0',55,cue='Seat both tabs. Hold both feet against the top edge.')
    joint(g.fasteners('web_l','P0'),'the left carriage side plate',tee=left)
    joint(g.fasteners('web_r','P0'),'the right carriage side plate',tee=right)
    note('Hold the feet down while tightening. Check against the light for a gap under either foot.','web_l web_r P0',cue='Hold feet down while tightening. Check for daylight.')
    # (9 Dec) The guide bushes are bonded with the bars in place (front-rails chapter): the web holes stay empty here.
    g.station='fork'
    add('sp_in','Keep the bearing face horizontal and place the thin spacer ring on it. Use two removable locating pins so the ring stays centred as the carriage comes down.',behind,'brg_i',cue='Bearing horizontal. Centre ring on two temporary pins.')
    g.transfer('carriage','Align the carriage front plate to the inner bearing ring. Keep the steering pin clear. Start two fasteners before removing the locating pins and fitting the remaining screws.',behind,'sp_in st_pin',62,cue='Start two fasteners before removing the locating pins.')
    # (9 Dec, D1) The screws behind the carriage rib, with the rib fitted: a head or washer that cannot pass the rib's hole goes
    # into the 22.5 mm gap between the front plate and the rib sideways from above, then along the screw's axis.
    plate=g.fasteners('P0','brg_i')
    def through_rib(keys,axis):return not g.base_check.path(keys,{'rib'},tuple(40*np.asarray(axis)))
    hidden=[k for k in plate if not through_rib([k]+g.stack(k)['head'],g.axis(k))]
    joint([k for k in plate if k not in hidden],'the carriage front plate and inner bearing')
    for k in hidden:
        a=np.asarray(g.axis(k),float);n=np.asarray(up,float)-(np.asarray(up)@a)*a;n/=np.linalg.norm(n)
        sideways=lambda along:[(along*a+60*n).round(3).tolist(),(along*a).round(3).tolist(),[0,0,0]]
        for w in g.stack(k)['head']:
            g.op([w],'Slide the hardened washer sideways into the gap between the front plate and the rib first, onto its hole.',near='P0 rib',path=sideways(3),
                 cue='Washer sideways into the gap first.')
        # (10 Dec, final fix round; assembly-guide:F8) their torque through the rib's holes: the listed torque screwdriver on its long bit (its access checked there)
        if through_rib([k],a):
            tool=slim_tool(4,checked_torque('brg_i'))
            g.op([k],"Then feed the "+label(g.parts[k])+" through the rib's Ø9 hole along its axis, through the washer. Turn it in with a 4 mm hex key"+(f"; tighten it with {tool} through the same hole." if tool else "."),a,'P0 rib',travel=40,
                 cue="Through the rib's Ø9 hole. 4 mm key"+(f"; tighten with {tool}." if tool else "."))
        else:
            tool=slim_tool(3,checked_torque('brg_c'))
            g.op([k],'Lower the '+label(g.parts[k])+" sideways from above into the gap between the front plate and the rib, then push it along its axis into its countersink. Turn it in with a 3 mm hex key through the rib's Ø6.5 hole"+(f"; tighten it with {tool} through the same hole." if tool else "."),
                 near='P0 rib',path=sideways(float(length(k) or 20)),cue="In sideways from above, then along its axis. 3 mm key through the Ø6.5 hole"+(f"; tighten with {tool}." if tool else "."))

    add('yoke yoke_2','Stack the two identical 4 mm yoke halves face to face, align their windows and feed them together through the side-plate slots. Guide the window around the steering pin.',near='web_l web_r',group=True,manual='alignment',cue='Stack both 4 mm halves. Guide the aligned windows around the steering pin.')
    add('espr_l','Place the left spring end plate in the wide end of the yoke window.',near='yoke web_l',manual='alignment')
    add('dspring','Place the specified die spring against the left end plate. Select the spring for the rider weight in the build notes.',near='espr_l yoke',manual='flex',cue='Use the spring specified for rider weight.')
    add('espr_r','Capture the spring with the right end plate in the other end of the window.',near='dspring yoke',manual='alignment')

    chapter('Fit the front wheel')
    add('ftyre frim fbearings axf_spacer','Raise the complete front wheel between the fork legs. The bearings and internal sleeve stay in the hub.',down,'leg_l leg_r',125,True)
    add('axf_s_l axf_s_r','Hold the external 8 mm sleeve between the bearing and the adjacent fork leg; line up the bores.',down,'fbearings',cue='Hold the 8 mm sleeve against the bearing until the axle captures it.')
    joint('axf','the left countersink, both sleeves, front hub and right leg')

    chapter('Install the slide bars and front rails',7)
    # A bonded joint: the bush has no fastener, its adhesive and activator come from the model (cad8_front.BUSH['bond']).
    try:
        from cad8_front import BUSH
        adhesive,activator=(BUSH.get('bond','retaining adhesive + activator').split(' + ')+['the activator'])[:2]
    except ImportError:
        adhesive,activator='the retaining adhesive','the activator'
    # (10 Dec, assembly-guide:F3, hardware:F5) everything the bars are bolted to is prepared on the bench FIRST (the rails with their brackets,
    # the spring holder, the lock bar): from the first bonded bush to the rails on the bar ends nothing waits on a bench while the adhesive
    # sets (until 10 Dec 43 operations came between them). Then one bar at a time: its bushes, the part between them, the bar at once.
    for rail,side,numbers in (('rail_fl','left',(7,9)),('rail_fr','right',(8,10))):
        g.station=side+' front rail'
        add(rail,f'Lay the {side} front rail on the bench, outside face up, ready for its deck brackets.')
        brackets(numbers)
    # (9 Dec) The spring holder goes on the loose right rail, where its locknuts can be reached; the band end waits for the filler.
    g.station='spring holder'
    add('cfs_drum','Support the printed spring drum on the bench.')
    add('cfs_coil','Keep control of the free end and lower the coil over the vertical drum axis. Wear gloves and eye protection.',up,'cfs_drum',cue='Gloves and eye protection. Control the spring end as the coil seats.')
    add('cfs_hold','Capture the drum and coil in the holder with the band exit unobstructed.',near='cfs_drum',manual='alignment')
    g.station='right front rail'
    g.transfer('spring holder','Offer the loaded holder to the inside of the right rail, keeping hold of the spring end.',left,'rail_fr')
    joint(g.fasteners('cfs_hold','rail_fr'),'the spring holder and right rail')
    note('Tape the free band end to the holder. It is fixed to the filler arm later (wheel-shift spring).','cfs_hold',cue='Tape the band end to the holder for now.')
    g.station='lock bar'
    add('cbar','Set the lock bar on the bench, with its bottom slot open and both forward faces identified.')
    joint(g.fasteners('cbar',exact=True),'the lock-bar spring post')
    guides=g.fasteners('cbar','lt_sl*')
    guide_stack={k:g.stack(k) for k in guides}
    for screw in guides:
        add(screw,f'Insert the {label(g.parts[screw])} from the front while the lock bar is accessible.',face,'cbar')
    g.station='fork'
    note(f'Have the two rails, the lock bar, the four bar bolts with their washers and four temporary guide studs ready before you start. Degrease the four web holes and the bushes. '
         f'Spray {activator} into the four holes and let it dry for one minute. From the first bush to the four bar bolts started, work without a pause: '
         f'with the activator the adhesive starts to hold after about 10 minutes (Henkel\'s data for LOCTITE 660 with SF 7649).',
         'web_l web_r',cue='Rails, lock bar and bolts ready. Degrease. Activator in the four holes; dry one minute. Then no pause.')
    g.chapters[-1]['ops'][-1]['action']='Everything ready; activator in the four holes'
    for i in (1,2):
        add(f'bush_{i}l',f'Bar {i}: put a thin ring of {adhesive} on the outside of the bush only (none on its bore or its shoulder face). Push it into the left web hole from the inside with a twist until its shoulder seats on the web.',right,'web_l',
            cue=f'Bar {i}: adhesive on the outside only. Shoulder on the inner face.')
        add(f'bush_ring_{i}','Centre the shim ring over the right web hole on the inside face.',left,'web_r',cue='Centre the shim over the hole.')
        add(f'bush_{i}r','Bond the right bush the same way, through the shim ring into the right web, until its shoulder seats on the ring.',left,f'bush_ring_{i}',cue='Adhesive on the outside only. Shoulder on the shim.')
        if i==1:add('bar_tube_1','Position the printed spacer tube between the opposed bushes on bar 1.',up,'bush_1l bush_1r')
        else:add('lt_fill','Position the filler between the bushes on bar 2 with its tab engaged in the rib slot.',near='rib bush_2l bush_2r',manual='alignment')
        add(f'bar_{i}','At once, within a minute of its first bush: pass the ground bar through both bonded bushes and the part between them. The bar centres the bushes while the adhesive is wet, and they cure on it. Centre its ends.',
            left,f'bush_{i}l bush_{i}r',190,cue='At once: the bar through both bushes. It centres them; they cure on it.')
    add('bsh_1l bsh_2l','Thread a temporary guide stud into this left bar end and slide the thick DIN 6340 washer onto it. Leave it in place while bringing the rail up.',left,'bar_1 bar_2',cue='Left bar end. Retain the DIN 6340 washer on a temporary stud.')
    g.transfer('left front rail','Align the left front rail, brackets outside, with both bar-end washers.',left,'bsh_1l bsh_2l')
    g.transfer('lock bar','Place the prepared lock bar between the rail positions, open slot down.',right,'rail_fl',45)
    add('bsh_1r bsh_2r','Thread a temporary guide stud into this right bar end. Slide the thick DIN 6340 washer onto the stud and leave it there until the rail is in place.',right,'bar_1 bar_2',cue='Right bar end. Retain the DIN 6340 washer on a temporary stud.')
    g.transfer('right front rail','Bring the right front rail, with its brackets and the spring holder, onto the two bar-end washers and align the lock-bar mounting hole.',right,'bsh_1r bsh_2r cbar')
    bar_bolts=[]
    for i in (1,2):
        for s in ('l','r'):
            key='bar_w_'+str(i)+s
            screw=g.fasteners('rail_f'+s,'bar_'+str(i))[0];bar_bolts.append(screw)
            g.loaded(screw,[key],'Replace only the stud at this hole. Pass the loaded bolt through the rail and start it in the bar end, snug only and with no thread locker yet; the other stud or bolt keeps the rail located.',near='rail_f'+s+' bar_'+str(i),
                     cue='Replace only this stud. Bolt snug, no thread locker yet.')
    joint(g.fasteners('rail_fl rail_fr','cbar'),'the rail and lock bar',tee=up)
    note('Set the head at its home stop. Wipe the squeezed-out adhesive off both faces of each web now, before it sets. Leave the head untouched for 24 hours at 20 °C or warmer '
         '(Henkel\'s strengths are after 24 h at 22 °C; it cures slower when colder: below 20 °C give it 72 hours). Then check that the head slides end to end by hand with no play you can feel, and that the stop screw tips clear the rails.',
         'web_l web_r rail_fl rail_fr',cue='Home stop. Wipe both faces of each web. 24 h at 20 °C or warmer. Then: slides end to end, no play.')
    g.chapters[-1]['ops'][-1]['action']='Home stop, wipe, then 24 h to cure'
    tighten(bar_bolts,f'After the cure, one bar-end bolt at a time: take it out, put {LOCKER_TEXT} on its thread, refit it and tighten it to the torque shown '
            '(a hard side hit can turn a bar\'s end by a fraction of a degree).',locker=True,action='After the cure: thread-lock and tighten the bar bolts one at a time',
            cue=f'One bolt at a time: out, {LOCKER} on the thread, back in, tighten.')

    chapter('Assemble and fit the pull-up latch',8)
    g.station='latch'
    add('latch pemk_*','Set the lip plate on the bench. Identify its two shop-pressed key nuts.',group=True)
    key_screws=g.fasteners('latch','latch_key')
    key_washers=[w for k in key_screws for w in g.stack(k)['head']+g.stack(k)['far']]
    add(' '.join(key_washers),'Rest the lip plate flat with the key face up. Start a temporary locating stud in the pressed nut at this hole and slide the washer over the stud.',face,'latch',cue='Key face up. Locate washer on a temporary stud.')
    add('latch_key','Lower the key over both studs and onto the supported washers, tooth down. Replace one stud at a time with its permanent screw.',face,'latch',cue='Tooth down. Replace one stud at a time.')
    joint(key_screws,'the key and the pressed nut in the lip plate')
    # (integration, 10 Dec; order review fasteners:F15 c) a real DIN 7991 head sinks deeper in its seat than the CAD's: the M5 x 14 tips may stand that much past their pressed-in
    # nuts (a shorter M5 x 12 would leave only 1.4 mm of the nuts' 3.4 mm thread); the finger cup's groove leaves 1.0 mm behind a flush tip (1.8 since 11 Dec, cad8_latch CUP['groove']: 1.0 at the limit). (integration, 11 Dec) the limit
    # follows the CAD's seats (key_tip_max: 0.8 in the 10.3 seats of the final fix round, 0.6 was typed for the 10.8 seats)
    tip_=key_tip_max()
    tighten(key_screws,f'Put {LOCKER_TEXT} on both screws and tighten them to only 2 N·m: more pulls the pressed nuts out. Their tips end flush with the pressed-in nuts or up to {tip_:g} mm past them, never more: '
            'file a longer tip back.',2.0,True,'Thread-lock the two key screws; only 2 N·m',cue=f'{LOCKER} on both; only 2 N·m. Tips at most {tip_:g} mm past the nuts.')
    g.station='fork'
    # Along each guide screw from its head: the lock bar, a large washer, the sleeve, the lip plate, a large washer and the locknut.
    inner=[w for k in guides for w in (guide_stack[k]['far'] or guide_stack[k]['head'])[:1]]
    outer=[w for k in guides for w in (guide_stack[k]['far'] or guide_stack[k]['head'])[1:2]]
    add(' '.join(inner),'Slip the first large washer onto this guide screw behind the lock bar.',behind,'cbar')
    add('lt_sl*','Fit the sleeve onto the guide screw against the large washer.',behind,'cbar')
    # (9 Dec, mechanical agent) LIFT, PUSH, DROP: lifted 8 mm along its own travel, pushed 35 mm along the sleeves, dropped onto
    # their lower stop. The straight path cuts bar_2.
    lift=(face[1]*-1,face[0],0)          # the latch's own travel: up the front face, square to the sleeves
    g.transfer('latch','Lift the joined key and lip plate 8 mm, push it 35 mm onto both sleeves from behind, then drop it onto their lower stop with the key tooth in the lock-bar slot.',
               near='lt_sl1 lt_sl2 cbar',path=[[35*behind[k]+8*lift[k] for k in range(3)],[8*lift[k] for k in range(3)],[0,0,0]],
               cue='Lift 8 mm, push onto the sleeves, drop onto the stop.')
    add(' '.join(outer),'Place the outer large washer over the guide screw, outside the lip plate.',behind,'latch')
    n0=len(g.chapters[-1]['ops'])
    add(' '.join(n for k in guides for n in guide_stack[k]['nuts']),'Start the locknut on the exposed guide screw and tighten it to 5 N·m. The lip must still slide on the sleeve.',behind,'latch')
    torque_on(n0,5.0)          # (10 Dec, assembly-guide:F7: 5 N·m was in the notes only)
    post=label(g.parts[g.fasteners('cbar',exact=True,placed=True)[0]]).split(' ')[0]
    add('lt_sp_l lt_sp_r',f'Hook the return spring to the lip-plate eye first. Stretch its other end onto the {post} post.',near='latch cbar',manual='flex',cue=f'Lip-plate eye first, then the {post} post.')
    note('Lift and release the lip. It must fall freely on both guides.','latch cbar',cue='Lift and release. Lip must fall freely.')

    chapter('Fit the wheel-shift spring',9)
    g.station='fork'
    add('cfs_band','Untape the band end. With the wheel centred, draw it to the filler arm and align its hole.',near='lt_fill cfs_hold',manual='flex')
    n0=len(g.chapters[-1]['ops'])
    joint(g.fasteners('lt_fill','cfs_band'),'the filler arm',tee=up)          # (9 Dec) its nut drops into the filler slot from above
    # (10 Dec, assembly-guide:F7: the band screw's torque was in the notes only; integration, 10 Dec: screws8 'fill', 0.2 N·m with medium thread locker: its nut bears on the print)
    torque_on(n0,checked_torque('fill') or 0.2,locker=True)

    chapter('Fit the front hinge leaves',10)
    for s,outer,inner in [('l',left,right),('r',right,left)]:
        add('leaf_'+s,'Hold the inner leaf against the inside face of the front rail.',inner,'rail_f'+s)
        add('lshim_'+s,'Use two removable alignment pins through the inner leaf and rail. Slide the 1 mm outer shim onto the pins and keep the leaf supported.',outer,'rail_f'+s,cue='Support leaf. Slide 1 mm shim over both pins.')
        add('leafo_'+s,'Guide the outer leaf onto the two pins. Start fasteners in the free holes first, then replace the pins; keep both leaves clamped during the exchange.',outer,'lshim_'+s,cue='Clamp leaves. Start screws in free holes before replacing the pins.')
        leaf_screws=g.fasteners('rail_f'+s,'leaf_'+s,'leafo_'+s)
        joint(leaf_screws,'the front rail and its hinge leaves')
        tighten(g.keys('leaf_'+s+' leafo_'+s)+leaf_screws+[n for k in leaf_screws for n in g.stack(k)['nuts']],
                f'Put {LOCKER_TEXT} on every screw\'s thread. Pull both leaves toward the hinge, as far as the screws\' play lets them go, and hold them there while you tighten the four nuts to the torque shown.',
                locker=True,action='Pull both leaves toward the hinge; thread-lock and tighten',cue=f'{LOCKER} on every thread. Leaves pulled toward the hinge while tightening.')

    chapter('Join the halves and fit the lock struts',11)
    g.station='board'
    g.transfer('fork','Support both halves level. Bring the rear rails between the front hinge leaves and align the hinge bores.',front,'rail_rl rail_rr',60,cue='Support both halves level. Align hinge bores.')
    g.set_hinge_open(True)
    g.station='hinge linkage'
    add('grip','Lay the grip in the released orientation shown. The prepared struts must stay swung clear of the hinge leaves while the linkage is lowered.',cue='Grip released. Keep struts swung clear.')
    for s,outer,inner,n in [('l',left,right,1),('r',right,left,2)]:
        # (integration, 11 Dec; made-parts, the grip end plates: the same outline, only the face of their pressed-in nut differs) the plate marked on arrival (order list,
        # grip_end_plate_left/right; their drawings name the FRONT face and ask for the mark)
        mark_={'l':'L','r':'R'}[s]
        add('endp_'+s+' pemg_'+s,f'Take the end plate marked {mark_} on arrival (the {"left" if s=="l" else "right"} one, by the face of its pressed-in nut, as its drawing shows). Align the three grip keys with it and seat it. The shop-installed nut faces the grip.',
            outer,'grip',24,True,cue=f'The plate marked {mark_}. Nut towards the grip.')
        add('drv_s_'+s,'Place the 2 mm spacer over the end plate nut on the outer face.',outer,'endp_'+s)
        drive=g.fasteners('endp_'+s)
        joint(drive,'the grip end plate')
        # (10 Dec, assembly-guide:F4, F1) the drive screw turns the lock strut: thread-locked. Its torque is the pressed-in nut's (PEM CLS-M6-2 in the
        # 6061 end plate): screws8 has no joint for it yet; the guide prints one as soon as screws8 has it (key 'grip' or a joint named for the grip)
        grip_t=checked_torque('grip','drive','grip end plate')
        tighten(drive,f'Put {LOCKER_TEXT} on the drive screw. '+(f'Tighten it to {grip_t:g} N·m.' if grip_t else 'Turn it in until its head seats firmly on the spacer: by hand on the short arm of the hex key, no more (the pressed-in nut holds less than the screw).')
                +' Its tip must sit flush with the nut.',grip_t,True,'Thread-lock the grip\'s drive screw',cue=f'{LOCKER} on the drive screw. Head seated; tip flush.')
        g.station='lock strut'
        add('strut_'+s,'Lay the lock strut on the bench with its tip hole accessible.')
        joint(g.fasteners('strut_'+s,'leaf_'+s),'the lock-strut tip')
        g.station='hinge linkage'
        g.transfer('lock strut','Slide the drive slot over the head of the grip screw from outside. Keep the strut and grip level.',outer,'endp_'+s,38)
        add('piv_s_'+s,'Insert the steel inner ring through the strut pivot bore.',outer,'strut_'+s)
        # (integration, 10 Dec; order review hardware:F3, the CAD lane's stack) the shims fill the ring so the O-ring is squeezed to 1.9 mm (0.6 mm, 24 %), measured and shimmed,
        # dry; from the rail side 2.0 (1.5 + 0.5), 2.0, 0.5, 0.3, 0.3, the O-ring, the strut, then 0.5 and 0.5 inside. Each shim's thickness from its order line's key (cad8_mid)
        def th(k):
            hit=re.search(r'x([\d.]+)$',str(g.parts[k].get('bom') or ''))
            return float(hit[1]) if hit else 0.0
        note('Before the shims go on, measure the inner ring\'s length L and the strut\'s thickness t with the caliper. All the shims together must make L - t - 1.9 mm (6.1 with the drawn 16 and 8), within 0.1 mm: '
             'if they do not, change a 0.5 mm shim for a 0.3 or add a 0.3 (the shims come in packs). Keep the O-ring and the shims dry: no oil or grease on them, their friction holds the lock.',
             'strut_'+s+' piv_s_'+s,cue='Measure ring L and strut t: the shims make L - t - 1.9 (within 0.1). O-ring and shims dry.')
        g.chapters[-1]['ops'][-1]['action']='Measure the ring and the strut; choose the shims'
        add(f'piv_c_{s}4','Slip the O-ring over the outer end of the inner ring and seat it against the strut.',near='piv_s_'+s,manual='flex')
        for ind in [i for i in (7,3,2,1,0) if f'piv_c_{s}{i}' in g.parts]:
            size=f"{th(f'piv_c_{s}{ind}'):g}"
            layers=stack_of(g.parts[f'piv_c_{s}{ind}'].get('bom','')) if size=='2' else ''          # (10 Dec, assembly-guide:F14) a 2 mm shim comes as a 1.5 and a 0.5
            add(f'piv_c_{s}{ind}',f"From outside, slide this {size} mm shim{f' (a stack: {layers} mm, both on)' if layers else ''} over the ring against the previous layer.",outer,'piv_s_'+s)
        for ind in [i for i in (5,6) if f'piv_c_{s}{i}' in g.parts]:
            add(f'piv_c_{s}{ind}',f"From inside, slide the {th(f'piv_c_{s}{ind}'):g} mm shim onto the ring.",inner,'piv_s_'+s)
    g.station='board'
    for s,inner,n in [('l',right,1),('r',left,2)]:
        add(f'piv_w_{s}*','Use a short temporary pilot from the outside of the rail to carry the inside pivot washers. Hold them against the rail with a removable clip as the linkage is lowered; replace the pilot with the pivot bolt.',inner,'rail_r'+s,cue='Hold inside washers on a clipped pilot. Replace pilot with pivot bolt.')
    g.transfer('hinge linkage','Keep the grip turned to release. Support both struts and their shims while lowering the prepared linkage between the rear rails. Align the grip and both pivot bores.',up,'rail_rl rail_rr',cue='Grip released. Support both struts and shims as the linkage seats.')
    add('pin','Feed the hinge pin through the aligned leaves, rear rails and grip.',right,'grip rail_rr',235)
    pin_ends=g.fasteners('pin',exact=True)
    joint(pin_ends,'the threaded hinge-pin end')
    # (10 Dec, assembly-guide:F4) the two screws are the pin's only axial hold: tightened, thread-locked, on their M10 washers. The torque is
    # screws8's when it has the joint; until then 20 N·m, from screws8's own formula (VDI 2230; M8 10.9 button head, the ordered 300 HV
    # M10 washer, 14 mm in the pin's thread): lowest clamp 4.7 kN, highest 18.2 kN, 62 % of yield, the head at 73 % of ISO 7380's limit
    pin_t=checked_torque('pin_end','pinend','hinge pin') or 20.0
    washer=label(g.parts[g.stack(pin_ends[0])['head'][0]]) if g.stack(pin_ends[0])['head'] else 'M10 washer'
    tighten(pin_ends,f'Check that each screw has its {washer} (Ø20) under the head: an M8 washer (Ø16) passes through the leaves\' Ø16.3 holes and would not hold the pin. '
            f'Put {LOCKER_TEXT} on both screws and tighten them to {pin_t:g} N·m, holding the pin. The pin must still turn freely.',
            pin_t,True,f'Thread-lock and tighten both pin-end screws ({washer} under each)',cue=f'{washer} (Ø20) under each head. {LOCKER}; {pin_t:g} N·m. Pin turns freely.')
    for s,outer,inner,n in [('l',left,right,1),('r',right,left,2)]:
        pivot=g.fasteners('rail_r'+s,'strut_'+s)[0];nut=g.stack(pivot)['nuts'][0]
        g.loaded(pivot,['piv_wo_'+s],'Feed the loaded pivot bolt through the rail, two inner washers and the pivot ring.',near='rail_r'+s+' piv_s_'+s)
        add(nut,f'Start the {label(g.parts[nut])} against the ring and tighten to the pivot torque.',inner,'piv_s_'+s)
        from screws8 import SCREWS
        g.chapters[-1]['ops'][-1]['torqueNm']=next(j.torque for j in SCREWS if j.key=='strut')
    g.lock_hinge()

    chapter('Check the latch before covering it',12)
    # (integration, 10 Dec; hardware:F3) the O-rings' hold is an estimate (hand8): the bench test is the evidence (a check of its own, after the hinge chapter ends on its lock)
    note('Bench test: with both pivot nuts at their torque, twist the grip to lock, let go, and shake the board hard by hand; then the same with the grip open. It must stay where you left it each time. '
         'If it moves, take the stack apart and shim it 0.1 to 0.2 mm tighter.','grip strut_l strut_r',cue='Locked, then open: shake the board. The grip stays where you left it.')
    g.chapters[-1]['ops'][-1]['action']='Bench test: the grip stays where it is left'
    note('Pull the lip up. Check that the wheel shifts to its outer stop and stays there.','latch rail_fl rail_fr',cue='Lift lip. Wheel must stay at outer stop.')
    note('Push the wheel home. Check that the lip drops fully and the wheel locks. Repeat ten times before fitting the decks.','latch cbar',cue='Push wheel home. Check lock ten times before fitting decks.')

    chapter('Build and seal the battery box',22 if kit=='public' and len(notes)>22 else 3,4)          # (10 Dec, assembly-guide:F6: the thermal pad on the rail is the public kit's only)
    g.station='bulkhead'
    add('bulk_r pemb_*','Support the rear bulkhead. Its four rail nuts were pressed into the flanges by the shop.',group=True)
    for s,axis,i in [('l',right,1),('r',left,2)]:
        add('lug_'+s+' pemh_'+str(i),'Position the hatch lug against the bulkhead. Its shop-installed nut faces the hatch screw.',axis,'bulk_r',22,True)
    joint(g.fasteners('bulk_r','lug_*'),'the marked hatch mounting point')
    g.station='board'
    # (9 Dec) The side plates go on right after their tapes, before the bulkhead and its lugs close the space they come in through.
    add('tape_l tape_r','Clean the rail and press the 19 mm double-sided tape along its inner lower edge.',near='rail_rl rail_rr',manual='flex')
    if kit=='public':add('pub_pad_1','Build up the thermal pad on the inside of the left rail, above the tape, before covering it.',near='rail_rl',manual='flex')
    if kit=='mine' and has('hd75_railpad'):          # (10 Dec, item 6) the HD75's heat path into the rail
        hole_=re.search(r'Ø([\d.]+) holes',g.parts['hd75_railpad'].get('name',''))          # (11 Dec: Ø12 round the spacer washers, the CAD's)
        add('hd75_railpad','Lay three layers of the 0.5 mm thermal pad on the inside of the left rail behind the controller\'s place, above the tape, '
            +(f'with two Ø{hole_[1]} holes punched round the two M5 holes ({hole_[1]} mm punch)' if hole_ else 'round the two M5 holes')+', before the side plate covers it.',near='rail_rl',manual='flex')
    if has('tape_r2'):          # (integration, 11 Dec) the CAD lane's filler under the right side plate's two M5 (both kits: the side plates, rails and screws are shared)
        th_=(re.search(r'Ø([\d.]+) holes',g.parts['tape_r2'].get('name','')) or [None,'8'])[1]          # (11 Dec: Ø12 round the spacer washers, the CAD's; was Ø8 round the screws)
        add('tape_r2',f'Cut a second piece of the 19 mm tape as long as the side plate\'s band (the viewer shows it), punch its two Ø{th_} holes ({th_} mm punch) and press it onto the right rail above the first tape, '
            'round the two M5 holes: it fills the gap there round the spacer washers, which carry the screws\' clamp.',
            near='rail_rr',manual='flex',cue=f'Second tape piece, two Ø{th_} holes, round the right rail\'s two M5 holes.')
    # (11 Dec; hardware, the filler's new problem) a hardened M5 washer in each of the side plates' M5 holes, between the plate and the rail: it carries the screws' clamp
    #   (the tape and the rail pad round it are foam and pad). Placed on the rail before the plate covers it; the joint below then fits only the screws, washers and nuts outside
    for s,axis in [('l',right),('r',left)]:
        spacers=[k for k,q in g.parts.items() if g.kind(k)=='washer' and 'side_'+s in q.get('allow',[]) and 'rail_r'+s in q.get('allow',[]) and k not in g.where]          # (12 Dec: by the joint data, the 9 Dec rule; its outer washer names the rail only)
        if spacers:
            # (no grease to hold them: it would reach the tape round them) a temporary M5 through the rail from outside holds each one and lines up the plate
            add(' '.join(spacers),'Push a spare M5 screw through each of the rail\'s two M5 holes above the tape from outside, as a temporary stud, and slide an M5 washer onto it against the rail, '
                'inside the hole punched round it: the spacer that carries the screw\'s clamp between the side plate and the rail. The plate goes on over the studs; pull them out before its own screws go in.',
                axis,'rail_r'+s,manual='alignment',cue='A temporary M5 stud through the rail from outside, an M5 washer on it against the rail: the spacer under the plate.')
    for s,axis in [('l',right),('r',left)]:
        add('side_'+s,'Press this side plate onto the rail tape, its lower edge flush with the lower edge of the rail.',axis,'tape_'+s,25)
    n0=len(g.chapters[-1]['ops'])
    joint(g.fasteners('side_r','rail_rr'),'the right side plate and rail')
    torque_on(n0,5.0)          # (10 Dec, assembly-guide:F7: 5 N·m was in the notes only)
    if kit=='public' and 'pub_sidefix_screw_1' in g.parts:
        for i in (1,2):
            bolt=f'pub_sidefix_screw_{i}'
            add(bolt,'Insert the M5 button screw through the left side plate and rail from inside.',right,'side_l rail_rl')
            add(f'pub_sidefix_washer_{i}','Place the flat washer over the screw on the outside of the rail.',left,bolt)
            add(f'pub_sidefix_nut_{i}','Hold the screw from inside and secure the wall with the self-locking nut.',left,bolt)
            g.tools(g.chapters[-1]['ops'][-1], [bolt, f'pub_sidefix_nut_{i}'], final=True)
    # (9 Dec, design 8ad4bd96) the left side plate on its own M5 screws too (the HD75 now sits on hook-and-loop)
    left_screws=[k for k in g.fasteners('side_l','rail_rl') if k not in g.where]
    if left_screws:
        n0=len(g.chapters[-1]['ops'])
        joint(left_screws,'the left side plate and rail')
        torque_on(n0,5.0)
    g.transfer('bulkhead','Position the prepared bulkhead between the rails and side plates with its flange facing the motor.',up,'rail_rl rail_rr',80)
    add('bayf peme_* pemh_3 pemh_4','Lower the front panel between the rails and align its fixing holes. The shop-installed nuts stay on the panel.',up,'rail_rl rail_rr',85,True)
    # (9 Dec, design 8ad4bd96) your kit's main fuse is an in-line holder on the switch lid (its wiring chapter fits it): no shelf
    shelf=next((k for k in ('fshelf','pub_fshelf') if k in g.parts),None)
    if shelf:
        add(shelf+(' pemf_*' if has('pemf_*') else ''),'Position the fuse shelf against the inside of the panel with its two shop-installed nuts accessible.',right,'bayf',36,True)
        joint(g.fasteners('bayf',shelf),'the fuse-shelf mounting hole')
        block=next(k for k in ('fuseblk','pub_fuseblk') if k in g.parts)
        add(block,'Fit the empty fuse holder to its shelf, input lug facing the rear. Leave its fuse and wiring out for the water test.',up,shelf,cue='Input lug to rear. Leave fuse and wiring out for leak test.')
        joint(g.fasteners(block,shelf),'the fuse holder and shelf')
    if has('fsh_tape_*'):add('fsh_tape_*','Press the sealing tape patch inside the front panel as shown.',near='bayf',manual='flex')
    n0=len(g.chapters[-1]['ops'])
    joint(g.fasteners('rail_rl rail_rr','bayf bulk_r'),'the rail and panel flange')
    torque_on(n0,5.0)
    try:          # (10 Dec, electrical:F8) where the window goes: the model's place for it (cad8_bay.SV), never a number typed here
        import cad8_bay
        wy,wz=cad8_bay.SV['window'];at=f' at ({wy:g}, {wz:g}) on the panel\'s drawing'
    except (ImportError,KeyError,AttributeError):
        at=''
    add('win',f'Centre the radio window on its cut-out{at}, on the back of the front panel, and tape it down on all four edges.',near='bayf',manual='flex',cue=f'Centre the window on its cut-out{at}. Tape all four edges.')
    add('seal_t[0-9]*','Press the indicated butyl tape patch over the internal seam. Trim it flush with the lower sealing edge.',near='bulk_r bayf side_l side_r',manual='flex',cue='Trim butyl flush with the lower seal edge.')

    chapter('Fit the decks and brackets',13)
    add('seal_top','Press the top foam strip around the four box walls as one continuous frame.',near='bayf bulk_r',manual='flex')
    g.station='front deck'
    add('deck_f','Support the front deck with its underside accessible. Smooth the finger-hole edges as described in the build notes.')
    add('cup','Locate the finger cup beneath the front deck opening and align the two holes.',down,'deck_f')
    joint(g.fasteners('deck_f','cup'),'the front deck and finger cup')
    g.station='board'
    g.transfer('front deck','Lower the prepared front deck onto its rail tabs. Check contact before fitting screws.',up,'rail_fl rail_fr',cue='Seat front deck on tabs. Check contact before fitting screws.')
    add('deck_r','Set the rear deck on the rear tabs and top seal. Check the kick gap before tightening.',up,'rail_rl rail_rr',cue='Check the kick gap before tightening.')
    # (9 Dec) phase by phase over the ten brackets (all screws, rubber washers, steel washers, locknuts): each step shows once
    deck={i:g.fasteners('deck_f deck_r','clip_'+str(i))[0] for i in range(1,11)}
    for i,screw in deck.items():
        add(screw,'Insert the countersunk screw perpendicular to this section of deck, through the deck and the round bracket hole.',g.axis(screw),'clip_'+str(i),42)
    # (9 Dec, mechanical agent) from outboard, under the bracket's leg onto the screw tip (9 and 10: sideways just below the tip,
    # then up the screw); the nut is held with a 7 mm open-end spanner from outboard while the screw turns from the deck top.
    for i,screw in deck.items():
        add(f'clipr_{i}','From outboard, slide the rubber washer under the bracket leg onto the screw tip.',-g.axis(screw),'clip_'+str(i))
    for i,screw in deck.items():
        for washer in g.stack(screw)['far']:
            add(washer,'Then the steel washer, onto the screw below the rubber washer.',-g.axis(screw),'clip_'+str(i))
    for i,screw in deck.items():
        nut=g.stack(screw)['nuts'][0]
        # (integration, 10 Dec; order review fasteners:F10 / assembly-guide:F15) set by the rubber's squeeze, not a torque (hand8 'Deck joints')
        nut_op=g.op([nut],'Start the locknut on the screw tip. Hold it with an open-end spanner from outboard (jaw toward the rail, handle out past the bracket edge) and turn the countersunk screw from the deck top '
                    'until the 3 mm rubber washer is squeezed to 1.5 mm (the caliper at its edge). No torque value: the lock nut stays where it is set.',-g.axis(screw),['clip_'+str(i)],
                    cue='Start the locknut. Hold it with the open-end spanner from outboard; turn the screw from the deck top until the 3 mm rubber washer is 1.5 mm thick (the caliper at its edge). No torque value.')          # (10 Dec, final fix round; assembly-guide:F7: the rule printed nowhere on the step)
        nut_op['ringCounterhold']=dict(bolt=g.ids([screw])[0],side=[0,0,1 if g.parts[nut]['m'][11]>0 else -1])
    add('grip_f grip_r','Apply the grip tape with its openings aligned over the deck screws.',near='deck_f deck_r',manual='flex')

    chapter('Route the motor leads',14)
    lead_plate=next((k for k in LEAD_PLATE if k in g.parts),None)
    if lead_plate:
        # (10 Dec, final fix round, D1: PLACEHOLDER until the CAD lane's lead plate is merged; its part ids are LEAD_PLATE and LEAD_GROMMETS, the integration
        # renames them here if the CAD names them otherwise) the motor's four leads through four single-lead grommets in a 2 mm lead plate, screwed over the
        # bulkhead's window: each grommet rated for its lead's outer diameter, so nothing is pierced and no tape is needed
        grommets=[k for k in sorted(g.parts) if any(fnmatchcase(k,q) for q in LEAD_GROMMETS)]
        g.station='lead plate'
        add(lead_plate,'Lay the motor-lead plate on the bench, its outside face up.',cue='Lead plate on the bench, outside face up.')
        add(' '.join(grommets),'Press this single-lead grommet into its hole in the plate from outside until its groove sits on both faces of the plate.',near=lead_plate,manual='flex',
            cue='Grommet into its hole from outside; its groove on both faces.')
        seal=[k for k in sorted(g.parts) if k.startswith(lead_plate+'_') and k not in grommets and g.kind(k) not in ('shcs','bhcs','bhcsf','fhcs','hbolt','hnut','nyloc','fnut','washer','washerL')]
        if seal:          # (its seal or gasket, when the CAD models one as a part of its own: '<plate id>_...')
            add(' '.join(seal),'Lay the plate\'s seal on its inside face, round its edge, its holes over the plate\'s screw holes.',near=lead_plate,manual='flex',cue='Seal on the plate\'s inside face, holes lined up.')
        g.station='board'
        add('w_mot','Before you cut the motor\'s plug off, mark each motor lead with the controller phase it meets today (A, B, C), and photograph the sensor plug from both sides before you take its pins out: keep both. '
                    'Then pass each lead through its own grommet in the plate, the sensor lead through the one sized for it, before their plugs go on.',near='motor '+lead_plate,manual='flex',
            cue='First mark each motor lead A/B/C and photograph the sensor plug. Each lead through its own grommet, before the plugs.')
        g.transfer('lead plate','Slide the plate along the leads to the bulkhead and hold it over its window, its seal against the bulkhead.',near='bulk_r',cue='Plate with its seal over the window.')
        n0=len(g.chapters[-1]['ops'])
        joint(g.fasteners(lead_plate,'bulk_r'),'the lead plate and bulkhead')
        plate_t=checked_torque('lead_plate','lplate','lead plate')          # (screws8's joint for its screws, once the CAD lane adds one)
        if plate_t:torque_on(n0,plate_t)
    else:
        add('grommet','Seat the closed grommet in the bulkhead opening.',near='bulk_r',manual='flex')
        # (10 Dec, electrical:F3) the motor's plug is cut off and its sensor plug's pins come out: the order they had is recorded first, for the
        # controller's detection at the first power-up
        add('w_mot','Before you cut the motor\'s plug off, mark each motor lead with the controller phase it meets today (A, B, C), and photograph the sensor plug from both sides before you take its pins out: keep both. '
                    'Then pierce the grommet and pass the three motor leads and the sensor lead through one by one, before their plugs go on. Reseal inside.',near='grommet motor',manual='flex',
            cue='First mark each motor lead A/B/C and photograph the sensor plug. Feed the leads one by one, before the plugs. Reseal inside.')

    chapter('Close the empty enclosure and leak-test',16)
    if 'pub_button' in g.parts:          # (9 Dec, option 1) the Ubox's latching button, recessed in its printed guard on a 1 mm EPDM ring
        add('pub_btngasket','Lay the 1 mm EPDM ring on the outside of the panel, centred on the button hole.',near='bayf',manual='flex')
        add('pub_btnguard','Hold the printed guard on the ring, its U open upwards under the deck strip.',near='bayf',manual='alignment',cue='Guard on the ring. U open upwards.')
        add('pub_button','Push the power button with its O-ring through the guard and the panel from outside. Inside, start its nut by hand and tighten it while holding the guard square.',front,'pub_btnguard',cue='Button through guard and panel. Nut inside, guard square.')
    else:
        add('button','Seat the LED button from the outside with its O-ring behind the rim.',front,'bayf')
    if kit=='mine' or 'dcjack' in g.parts:
        note('Remove the nut and lock washer from the 5.5 mm charge jack. Slide the cap retaining ring against the jack head, then fit the silicone gasket.','bayf',cue='Remove nut and lock washer. Fit cap ring, then silicone gasket.')
        add('dcjack','From outside, match the two flats on the jack to the panel opening. Push the jack body through until the gasket meets the panel. The CAD detail includes the finished retaining hardware.',near='bayf',manual='alignment',cue='Match both flats; push until gasket meets panel.')
        note('From inside, slip the lock washer over the jack thread. Start the nut by hand and secure it while holding the flats aligned. Close the cap for the water test.','dcjack bayf',cue='Lock washer then nut inside. Hold flats aligned. Close cap.')
    if kit=='mine':
        if 'gxplug' in g.parts:add('gxplug','Remove the retaining nut from the auxiliary socket. Keep the O-ring behind the flange. Match the flat to the D-cut and insert the socket from outside.',near='bayf',manual='alignment',cue='O-ring behind flange. Match flat to D-cut.')
        if 'gxplug' in g.parts:note('Thread the nut onto the socket from inside and close its cap. Leave this auxiliary socket unwired in your kit.','gxplug bayf',cue='Tighten inside nut and close cap. Leave auxiliary socket unwired.')
        add('display','Remove the nylon nut. Place the EPDM gasket behind the bezel. Align the display key with the notch at the top and insert the body from outside.',near='bayf',manual='alignment',cue='EPDM gasket behind bezel. Match key to top notch.')
        note('From inside, start the M30 × 1.5 nylon retaining nut by hand. Seat the gasket evenly. Keep the display disconnected for the water test.','display bayf',cue='Start M30 × 1.5 nut by hand. Leave display disconnected.')
    else:
        if 'pub_carrier' in g.parts:
            add('pub_carrierseal','Position the EPDM face gasket beneath the carrier flange.',near='bayf',manual='flex')
            add('pub_carrier','Insert the recess from outside. Engage the carrier key and compress the face gasket.',near='bayf',manual='alignment')
            add('pub_carrierclip','From inside, seat the stainless retaining ring in the groove. Verify full seating and gasket contact.',near='pub_carrier',manual='alignment')
        add('pub_gx12','Remove the retaining nut. Place the O-ring behind the socket flange, align both flats with the keyed socket seat and insert the body from outside.',near='bayf',manual='alignment',cue='O-ring behind flange. Match flat to D-cut.')
        note('Fit the socket retaining nut from inside. Close the cap for the water test.','pub_gx12 bayf',cue='Tighten inside nut. Close cap for leak test.')
        if 'pub_seal_disp' in g.parts:add('pub_seal_disp','Seal the unused display hole from inside with the 38 mm tape disc. Press the edge down all round.',near='bayf',manual='flex',cue='Seal from inside with the 38 mm tape disc.')
    g.station='hatch'
    add('pan','Support the empty hatch with the inside facing up.')
    add('seal_pan','Apply the P-profile seal to the pan as one closed frame, hollow side outwards.',near='pan',manual='flex',cue='One continuous seal. Hollow side out.')
    add('foam_m','Stick the motor-side foam strip onto the pan at the motor plate contact.',near='pan',manual='flex')
    add('rubb_*','Rest the pan level on the bench, flange face up. Lay the rubber washer on the supported flange; use a removable pin through its hole to keep it centred.',up,'pan',cue='Flange up. Hold rubber washer on a removable pin.')
    g.station='board'
    g.transfer('hatch','Keep the pan horizontal, lift it with the washers resting on its flange and align the four lugs. Replace the locating pins one at a time with the thumb screws.',down,'bayf bulk_r',70,cue='Hatch level. Replace one pin at a time with a thumb screw.')
    add('thumb_*','Start the thumb screw from below. Once all four are engaged, tighten evenly by hand.',down,'pan',24)
    note('With dry paper inside, capped openings and power disconnected, perform the water test in the build notes. Open the hatch and inspect the paper. Continue only when dry.','pan',cue='Power disconnected. Cap openings; test with dry paper. Continue only when dry.')
    for k in g.keys('thumb_*'):
        g.station='removed screws'
        g.op([k],'Unscrew and set aside this thumb screw. Support the hatch as the last screw comes free.',down,travel=24,manual='remove',transfer=True,cue='Support hatch before removing the last screw.')
    g.station='open hatch'
    hatch=g.keys('pan foam_m seal_pan rubb_*')
    g.op(hatch,'Lower the hatch and retain its rubber washers. Keep the bottom open for electronics installation.',manual='remove',transfer=True,cue='Lower hatch. Retain rubber washers.')
    g.station='board'

    chapter('Install the electronics through the open bottom',15 if kit=='mine' else 17)
    solved=wiring_solve(kit)
    if kit=='mine':          # (10 Dec, electrical:F9) the receiver's battery-sense wire stays unconnected: insulated, tied back
        add('rx','Mount the receiver behind the radio window. Its thin blue battery-sense wire stays unconnected: cover its bare end with heat shrink and tie it back along the receiver\'s lead (the remote then shows no board voltage).',
            near='win',manual='alignment',cue='Receiver behind the window. Its blue sense wire: end in heat shrink, tied back, unconnected.')
    else:add('rx','Mount the receiver behind the radio window.',near='win',manual='alignment')
    if kit=='mine':
        # (10 Dec) the pan's foam first: the chapter ends on the board, where its wiring chapter goes on (that chapter draws the station its
        # chapter before ends on; with the battery moved into the wiring chapter, it drew the open hatch)
        g.station='open hatch'
        add('foam_b*','Stick the foam spring on the pan below the corresponding battery end.',near='pan',manual='flex')
        if has('foam_fuse'):          # (10 Dec) the main fuse holder stands on the switch's lid with its splash cap on (as sold): a 2 mm stop 1 mm under it
            add('foam_fuse','Stick the 2 mm foam stop (30 × 10, from the foam strip roll) on the pan under the main fuse holder: in a bump the holder lands on it, not on the pan.',near='pan',manual='flex')
        g.station='board'
        add('vhb','Apply the switch mounting tape to the clean left side plate.',near='side_l',manual='flex')
        add('antispark','Press the switch onto its tape, leaving the harness space shown.',near='vhb',manual='alignment')
        add('velcro_*','Stick the two hook-and-loop strips on the clean left side plate, below the side plate\'s M5 heads.',near='side_l',manual='flex')
        if has('hd75_pad'):          # (10 Dec, item 6) the HD75's heat path: the pad beside its strips (10 Dec, final fix round: its thickness the CAD's, D5 changes it)
            thick=re.search(r'pad ([\d.]+) mm',g.parts['hd75_pad'].get('name',''))
            add('hd75_pad',f"Stick the {thick[1] + ' mm ' if thick else ''}thermal pad on the side plate above the strips, its two holes round the side plate\'s M5 heads: the HD75\'s base presses onto it.",near='side_l velcro_2',manual='flex')
        room=usb_room(g.check,g.parts)
        _,bench=usb_words(room)
        if bench:          # (10 Dec, final fix round, D9) until the CAD lane's reach is merged: a short bench check of the USB-C plug, before the HD75 goes in
            # (11 Dec; D9) the card printed only a short cue (no word of the CAD's own finding, no hold): it prints the whole bench text now, and a HOLD line for chapter 23
            note(bench,'side_l',cue=bench)
            g.chapters[-1]['ops'][-1]['action']='Check your USB-C plug on the bench'
            g.chapters[-1]['ops'][-1]['holdCue']=('Chapter 23 (VESC Tool with the HD75 in the box) waits for this check. The port\'s place in the CAD is an estimate: measure it on the HD75 '
                                                 'and have the box checked with it before you buy a right-angle lead.')
        # (integration, 11 Dec; D5) the pad is thicker than the gap (the CAD lane's designed squeeze): the step says how far it is pressed, so the strips are pressed home
        sq_=re.search(r'pad ([\d.]+) mm.*?squeezed to (?:the )?([\d.]+) mm',g.parts['hd75_pad'].get('name','')) if has('hd75_pad') else None
        add('vesc','Offer the controller through the open bottom and press it onto the hook-and-loop strips'+((f' and its thermal pad: press it home until the strips engage (the pad squeezes from {sq_[1]} to {sq_[2]} mm).' if sq_ else ' and its thermal pad.') if has('hd75_pad') else '.'),near='velcro_1 velcro_2 side_l',manual='alignment')
        hold_=pad_hold() if has('hd75_pad') else None
        if hold_:          # (11 Dec; D5's new problem) the squeezed pad pushes the HD75 off its strips while the battery is out: a measured hold point before the bay is wired
            note(hold_[0],'vesc side_l',cue=hold_[0])
            g.chapters[-1]['ops'][-1]['action']='Check the HD75 stays on its strips (after 24 h)'
            g.chapters[-1]['ops'][-1]['holdCue']=hold_[1]
        add('bat_tpad foam_s*','Apply this pad to its mounting face before inserting the battery. Use the positions in the build notes.',manual='flex')
        # (10 Dec, electrical:F2) with a wiring solve the battery goes in at the END of its wiring chapter, after every harness joint is made and
        # its own leads are joined on the bench: nothing is soldered or crimped with the pack in the board or connected
        if 'battery' not in solved:
            add('battery','Lift the disconnected battery into the bay from underneath and align it between the side pads.',down,'bat_tpad foam_s1',72,cue='Battery disconnected. Lift between the side pads.')
    else:
        add('pub_pad_2 pub_ctrl_vhb*','Apply the marked pad or tape strip to the controller mounting area on the left side plate.',near='side_l',manual='flex')
        add('pub_ctrl'+(' pub_ctrl_leads' if has('pub_ctrl_leads') else ''),'Seat the controller on its edge against the left-side thermal pad and tape.',near='side_l',manual='alignment',group=True)
        add('pub_d1','Mount the port diode on its insulating thermal pad in the specified deck location.',near='deck_r',manual='alignment')
        add('pub_pub_tpad_*','Fit the marked thermal pad under the deck above its pack.',near='deck_r',manual='flex')
        for i in range(1,5):
            add(f'pub_pack_{i}',f'Lift disconnected pack {i} into the bay, aligning its lead exit and label with its slot.',down,'deck_r',74)
        g.station='pack tray'
        add('pub_tray','Lay out the tray with its ribs and marked connector positions visible.')
        add('pub_foam_*','Apply the indicated foam pad to its tray position.',near='pub_tray',manual='flex')
        add('pub_bms','Seat the BMS flat on the tray under the pack location.',near='pub_tray',manual='alignment')
        add('pub_ntc','Position the temperature sensor in the groove at the four-pack junction.',near='pub_tray',manual='flex')
        g.station='board'
        g.transfer('pack tray','Offer the prepared tray from underneath. Engage its ribs around the packs while keeping all leads free.',down,'pub_pack_1 pub_pack_4',80,cue='Engage tray ribs between packs. Keep leads clear.')
    # These CAD entries are flexible routes or bought connectors. The finished route,
    # terminals and labels are meaningful; a rigid translation of a routed wire is not.
    wire_patterns='w_*'+(' xt90_*' if has('xt90_*') else '')          # (10 Dec: the public kit has its own XT90-S pair, pub_xt90_*)
    if kit=='public':
        wire_patterns+=' pub_xt60_* pub_bal* pub_cplug* pub_pk* pub_he* pub_hs* pub_hm pub_spl_* pub_f[1-5] pub_hp pub_hn pub_c[1-4]* pub_ptc* pub_b[1-4] pub_s[016]* pub_h1 pub_t1'
        wire_patterns+=''.join(' '+q for q in ('pub_pw_*','pub_bul_p*','pub_xt90_*') if has(q))          # (10 Dec: and the public kit's own XT90-S pair)          # (9 Dec: the board's wires are the solver's, pw_*, once it has routed them)
    wiring=list(dict.fromkeys([k for k in g.keys(wire_patterns) if k not in g.where]+
                              [k for k in g.parts if k not in g.where and g.parts[k].get('bom')=='wiring']))
    wired=[]          # (10 Dec) what its wiring chapter places: the chapter declares it (check_assembly counts it like a step's), and it comes
    for k in sorted(solved&set(g.parts)-set(g.where)):          # after this chapter: so they are placed after this chapter's own steps (none of them may show them yet)
        wired.append(k)          # (9 Dec) placed by its wiring chapter (the kit's wiring solve): the in-line fuse, plugs, bullets
    if 'xt90_hrn' in solved and 'xt90_bat' in g.parts and 'xt90_bat' not in g.where and 'xt90_bat' not in wired:
        wired.append('xt90_bat')          # (9 Dec) the solve's XT90-S component is the mated pair: its chapter fits both halves (was an op of its own before its partner was placed)
    if 'xt30' in solved and 'xt30_f' in g.parts and 'xt30_f' not in g.where and 'xt30_f' not in wired:
        wired.append('xt30_f')          # (10 Dec) the same for the XT30 in the personal kit's charge leads: the solve's component is the pair, the CAD's xt30 its male half
    if solved and 'fuse_disp' in g.parts and 'fuse_disp' not in g.where and 'fuse_disp' not in wired:          # (10 Dec: since then a part of the solve itself)
        wired.append('fuse_disp')          # (integration, 10 Dec) the display's fuse is soldered into W13's + lead (cad8_bay, after the solve): its wire's step fits it
    for k in wiring:
        if k in g.where or k in wired:continue
        p=g.parts[k]
        if solved and p.get('bom')=='wiring':
            wired.append(k)          # (9 Dec) its wiring chapter (the kit's wiring solve) fits the wires, splices and plugs
            continue
        g.op([k],('Fit '+p['name']+' as shown.' if solved else 'Identify and route '+p['name']+'. Keep the main battery connector disconnected during routing.'),manual='route')
    for k in wired:g.where[k]='board'

    WIRED[(kit,rear)]=sorted(wired)
    if kit=='mine' and 'battery' in solved:
        # (10 Dec, electrical:F3) the first power-up, after the wiring chapter has plugged the XT90-S in last: the motor's phase pairing and its
        # sensor pins changed, so the controller learns them again with its maker's tool before the board rolls
        chapter(POWER_UP,20)
        note('Board upside down on the bench, both wheels free and nothing touching them. Switch on with the LED button. If anything smells, smokes or gets warm, switch off at once.',
             'antispark button vesc',cue='Upside down, wheels free. Switch on. Smell, smoke or heat: switch off at once.')
        g.chapters[-1]['ops'][-1]['action']='Switch on, the wheels free'          # (10 Dec, final fix round: a short name; its first sentence printed as a 3-line title)
        # (10 Dec, final fix round, D9 answered) a normal step: the USB-C goes into the port on the HD75's motor-lead end, where it lies; the HD75 stays on
        # its strips and its pad (until 10 Dec a HOLD that said to turn the HD75 out on leads cut too short for it)
        plug,_=usb_words()
        note(plug+' Connect VESC Tool, the VESC project\'s own setup program. The motor\'s phase pairing and its sensor pins have changed: run the motor setup wizard again '
             '(motor and hall-sensor detection), set the battery current limits for your pack, and write the configuration. The HD75 stays on its strips and its pad.',
             'vesc antispark',cue='USB-C into the HD75\'s motor-lead end, above the phase leads. VESC Tool: the motor setup wizard again (motor and halls), your pack\'s battery limits, write.')
        g.chapters[-1]['ops'][-1]['action']='Set up the controller again in VESC Tool'
        if usb_words()[1]:          # (11 Dec; D9: on HOLD until the port is measured) the step carries the hold its bench check sets
            g.chapters[-1]['ops'][-1]['holdCue']='Only once the chapter 21 bench check of your USB-C plug has cleared (the port\'s place in the CAD is an estimate until you measure it).'
        note('On a small throttle the rear wheel must turn the way the board rides. If it turns backwards, invert the motor direction in VESC Tool and try again. Then switch off.',
             'vesc rtyre',cue='Small throttle: the rear wheel turns the riding way (else invert it in VESC Tool). Switch off.')
        g.chapters[-1]['ops'][-1]['action']='Check the wheel turns the riding way'
        note('Before the first charge, measure the charge jack with a meter: the centre pin must read plus the pack\'s voltage (30 to 42 V) against the sleeve (the personal kit\'s charger, the SLS-4202, is centre-positive). If it reads minus, do not charge: swap the jack\'s two leads first.',
             'dcjack bayf',cue='Before the first charge: the jack\'s centre pin + 30 to 42 V against the sleeve. Minus: swap its leads first.')
        g.chapters[-1]['ops'][-1]['action']='Check the charge jack before the first charge'
    chapter('Refit the hatch and finish the checks',18,19)
    g.transfer('open hatch','Bring the hatch back up from below. Keep all four washers in position and the harness clear of the seal.',down,'bayf bulk_r',70,cue='Keep all four washers seated and leads clear of seal.')
    for k in g.keys('thumb_*'):
        g.op([k],'Refit this thumb screw from below and start it by hand.',down,'pan',24,transfer=True)
    note(f'Tighten the four thumb screws evenly. Check the latch, steering, fold and every recorded torque before use, the hinge pin\'s two end screws included. After the first 20 km recheck the torques and the belt: '
         f'run in, its span rings at {BT["f_used"][0]}-{BT["f_used"][1]} Hz (Gates: 0.7 to 0.8 of a new belt\'s tension); lower, re-set it on the bench fixture.','pan',
         cue=f'Tighten evenly. Check latch, steering, fold, torques. At 20 km: torques again; belt {BT["f_used"][0]}-{BT["f_used"][1]} Hz.')
    chapters=g.finish()
    # (10 Dec, hardware:F12, assembly-guide:F14) the chapter's parts list as the builder receives them: pieces of one bought part placed together (the
    # bearing's two rings) are one part, and a part bought as a stack of thinner ones says so
    boms={}
    for p in g.parts.values():boms.setdefault(label(p),set()).add(p.get('bom'))
    for c in chapters:
        for op in c['ops']:
            same={}
            for k in op['ids']:
                p=g.parts.get(k.split('@')[0]) or {}
                if p.get('bom'):same.setdefault((p['bom'],label(p)),set()).add(p.get('name',''))
            for (bom,name),full in same.items():
                for item in c['items']:
                    if len(full)>1 and item['name']==name and item['qty']>=len(full):
                        item['qty']-=len(full)-1;item['name']=name+' (one part: '+', '.join(sorted(f.rsplit(': ',1)[-1] for f in full))+')'
        for item in c['items']:
            kinds=boms.get(item['name'],set())
            layers=stack_of(next(iter(kinds))) if len(kinds)==1 else ''
            if layers:item['name']+=f' (each a stack of {layers} mm)'
    if rear=='plain':          # (10 Dec, assembly-guide:F11) the plain plates' own files (build8 maps them the same way for the order folders)
        own={p['file']:p['file']+'_PLAIN' for p in parts if str(p['id']).endswith('@plain') and p.get('src')=='MAKE' and p.get('file')}
        for c in chapters:
            for op in c['ops']:op['files']=sorted({own.get(f,f) for f in op.get('files',[])})
            for item in c['items']:item['file']=own.get(item['file'],item['file'])
    assign_torques(chapters,rear,free=set(motor_screws))
    return chapters


WIRED={}          # (10 Dec) (kit, rear): the parts its wiring chapter places
# (10 Dec, final fix round, D1) the part ids the guide expects of the CAD lane's motor-lead plate and its four single-lead grommets (fnmatch patterns): the
# first id found is the plate; the integration renames them here if the CAD names them otherwise
LEAD_PLATE=('lplate','lead_plate')
LEAD_GROMMETS=('lgrom_*','lead_grommet_*')
POWER_UP='Power up and set up the controller'          # (10 Dec, electrical:F3) your kit's chapter after its wiring


def wiring_solve(kit):
    """the CAD parts the kit's wiring solve places (out/wiring/<kit>/result.json), an empty set without one"""
    import wiring_guide
    result=wiring_guide.load(wiring_guide.V10/'out'/'wiring'/kit)
    return set((result or {}).get('parts',{}))


def energy_spec(kit,instructions):
    """(10 Dec, electrical:F2) how a kit's wiring chapter keeps the pack out of the work (wiring_guide.chapter orders it so): every harness
    joint first, with the pack out of the board; then the pack's own leads on the bench, one lead at a time, the other's end taped; the fuses,
    then a meter check that sees past them; and the XT90-S plugged in last, with the switch off. Only your kit's pack has leads soldered into the
    board's harness."""
    if kit!='mine':return None
    return dict(
        source=['battery'],
        notes=[instructions[21]] if len(instructions)>21 else [],
        start=dict(action='Keep the pack out of the board while you wire',
                   text='The pack stays out of the board, on the bench away from the box, with its own plug still on, until the last steps of this chapter: every harness joint is made with no pack in the board '
                        'or connected. Never solder or crimp with the pack connected. You need a soldering iron of at least 80 W with a chisel tip (the 8 AWG leads and the XT90-S cups), solder, heat shrink, a heat gun and a multimeter.'),
        texts={'xt90_hrn':'Place the XT90-S pair on edge at the pan in the passage in front of the battery, its two halves apart: the harness half (male, at the left) gets its leads W3 and W5 in this chapter, '
                          'the battery half (female) goes onto the pack\'s leads at its end. It flies on its leads: they are cut with their slack (the cut list), laid as a bow above it.',
               # (10 Dec, final fix round: D2 and D3 move the charge and display fuses: these words name no wire or place the move changes; the viewer shows where)
               'xt30':'Place the XT30 pair on edge at the pan in the passage, right of the XT90-S, its two halves apart: its harness half (male) gets its lead in this chapter, its female half goes onto the pack\'s charge leads at its end. It flies like the XT90-S.',
               'fuse_cap':'The main fuse holder\'s splash cap stays on its holder (as sold, its strap at the rear end); the 50 A fuse goes in under it near the end of this chapter, just before the meter check.',
               'fuse_disp':'The display\'s 0.5 A fuse (Littelfuse 0477.500MXEP): solder it into the + of the display pair between W13 and W13b, slide its heat shrink over it and lay it along the lead where the viewer shows it.'},
        live='Before the pack goes into the bay, with nothing else connected to it: one lead at a time, the other lead\'s end taped over (or its own plug still on), and each solder cup\'s cover or heat shrink pushed on before the next joint.',
        # (10 Dec, the box follows the personal kit's electronics) W15 ends in the XT30's female half (the pack's own charge leads, soldered on the bench like its main leads): no hold any more,
        # the pack comes out without a soldering iron (the XT30 parted outside the box)
        bench=[dict(action='Insulate the pack\'s display pigtail',
                    text='The pack\'s thin red and black display pigtail (its JST-SM plug) is always live and is not used: leave its plug on, shrink a piece of heat shrink over the plug\'s open end, and tie the pigtail to the pack\'s main leads.')],
        # (10 Dec, final fix round; order review electrical: the meter check could not see past the fuses) the fuses go in BEFORE the meter check, the pack still
        # out and apart: with both holders empty the check saw only the leads up to them, and a short past either fuse (the switch's input, the charge jack)
        # would first show when the XT90-S was plugged in
        fuses=dict(action='Fit the fuses (the pack still out)',
                   text='Switch off; the pack is still out of the board and its halves apart. Push the 50 A main fuse fully home in its holder and the holder\'s splash cap back on, and the 5 A charge fuse into its holder, its cap on. '
                        'They go in now, before the meter check, so the check sees through them.'),
        meter=dict(action='Check with a meter before the pack goes in',
                   text='Switch off. At the pack\'s XT90-S half: the pack\'s voltage (30 to 42 V), plus on its + mark; at the pack\'s XT30 half the same. At the harness halves of the XT90-S and the XT30: no short between + and − '
                        '(the meter must not read 0 to a few ohms): with the fuses in, it sees through them to the switch\'s input and to the charge jack. Only then go on.'),
        connect='Last, with the switch off: lift the pack into the bay between its pads, its two leads\' halves hanging below the box; join the XT30 in your hands below the box, then push the two XT90-S halves together last, in your hands below the box; '
                'lay both pairs on edge at the pan in the passage in front of the pack, their slack as a bow above them, no lead pinched. To store the board or take the pack out: the XT90-S apart first, then the XT30. '
                'Before any later work on the charge leads, part the XT30.',
        connect_action='Lift the pack in; join the XT30, plug the XT90-S in last')


def tools_list():
    """(integration, 10 Dec; assembly-guide:F8, the ORDER and GUIDE lanes' handoffs) the ONE tools and supplies list, sourcing8.TOOLS (the order pack's
    tools_and_supplies.csv), for the first pages of both PDFs: [dict(kind, item, mpn, use, have, shop, price)]"""
    try:
        import sourcing8
    except ImportError:
        return []
    rows=[];kits=set(example_edition().kits())
    for t in sourcing8.TOOLS:
        if t.get('kits') and not kits&set(t['kits']):continue          # (12 Dec) a tool for one kit only (sourcing8.TOOLS' kits): not in the public example's list
        if t.get('line'):have,price='in the order: line '+', '.join(t['line']),''
        else:have,price=t.get('have','to buy unless you have one'),(f"EUR {t['price']:.2f}" if t.get('price') else '')
        rows.append(dict(kind=t['kind'],item=t['item'],mpn=t.get('mpn',''),use=t['use'],have=have,shop=t.get('shop',''),price=price))
    return rows


def example_edition():
    """work/example_edition.py: which example this checkout shows (v10/example.json in the public tree; none in a development checkout)"""
    import importlib.util
    from pathlib import Path
    spec=importlib.util.spec_from_file_location('example_edition',Path(__file__).resolve().parents[1]/'work'/'example_edition.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def board_assembly(parts,instructions,design,cleared,check):
    kits={'mine':'Your kit','public':'Public four-pack kit'}
    kits={k:v for k,v in kits.items() if k in example_edition().kits(tuple(kits))}          # (12 Dec, the public example: only its kits' guides)
    rears={'frame':'Kickstand rear plates','plain':'Plain rear plates'}
    labels={f'{k}-{r}':f'{kn} · {rn}' for k,kn in kits.items() for r,rn in rears.items()}
    # (9 Dec) a kit with a wiring solve (out/wiring/<kit>/result.json) gets its wiring chapter, before the hatch is refitted
    import wiring_guide
    variants={f'{k}-{r}':sequence(parts,k,r,instructions,check) for k in kits for r in rears}
    wiring={}
    for key in labels:
        folder=wiring_guide.V10/'out'/'wiring'/key.split('-')[0]
        kit=key.split('-')[0];titles=[c['title'] for c in variants[key]]
        if wiring_guide.load(folder):wiring[key]=dict(source=wiring_guide.source(folder),tag=kit,before=POWER_UP if POWER_UP in titles else 'Refit the hatch and finish the checks',
                                                       placed=WIRED.get(tuple(key.split('-')),[]),          # (10 Dec) what its chapter places
                                                       **({'energy':energy_spec(kit,instructions)} if energy_spec(kit,instructions) else {}))
    return dict(brand='OWN·EVERYTHING',title=example_edition().name('Folding Board V9'),design=design,cleared=bool(cleared),labels=labels,**({'wiring':wiring} if wiring else {}),
                hingeBodies={p['id']:p['body'] for p in parts if p['body'] in ('grip','hookl','hookr')},
                torqueNote=TORQUE_NOTE,tools=tools_list(),variants=variants)
