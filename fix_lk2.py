s = open('/home/hatch/workspace/dropit/dropit.py', encoding='utf-8').read()
i = s.find('id="lkchangefolder"')
assert i > 0
seg = s[i:i + 600]
old_paths = '<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/><path d="M9 13h6"/><path d="M13 10l3 3-3 3"/>'
new_paths = '<path d="M17 2.1 21 6l-4 3.9"/><path d="M21 6H8"/><path d="M7 21.9 3 18l4-3.9"/><path d="M3 18h16"/>'
assert seg.count(old_paths) == 1, seg.count(old_paths)
seg2 = seg.replace(old_paths, new_paths)
open('/home/hatch/workspace/dropit/dropit.py', 'w', encoding='utf-8').write(s[:i] + seg2 + s[i + 600:])
print('done')
