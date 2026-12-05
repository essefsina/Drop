import io

p = '/home/hatch/workspace/dropit/dropit.py'
s = open(p, encoding='utf-8').read()
old = 'id=\\"lkchangefolder\\" data-tip=\\"Change the save folder for this address\\"><svg viewBox=\\"0 0 24 24\\" width=\\"18\\" height=\\"18\\" fill=\\"none\\" stroke=\\"currentColor\\" stroke-width=\\"2\\" stroke-linecap=\\"round\\" stroke-linejoin=\\"round\\" aria-hidden=\\"true\\"><path d=\\"M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z\\"/><path d=\\"M9 13h6\\"/><path d=\\"M13 10l3 3-3 3\\"/></svg> Change Folder</button>'
new = 'id=\\"lkchangefolder\\" data-tip=\\"Change the save folder for this address\\"><svg viewBox=\\"0 0 24 24\\" width=\\"18\\" height=\\"18\\" fill=\\"none\\" stroke=\\"currentColor\\" stroke-width=\\"2\\" stroke-linecap=\\"round\\" stroke-linejoin=\\"round\\" aria-hidden=\\"true\\"><path d=\\"M17 2.1 21 6l-4 3.9\\"/><path d=\\"M21 6H8\\"/><path d=\\"M7 21.9 3 18l4-3.9\\"/><path d=\\"M3 18h16\\"/></svg> Change Folder</button>'
print('count:', s.count(old))
assert s.count(old) == 1, 'no match'
open(p, 'w', encoding='utf-8').write(s.replace(old, new))
print('done')
