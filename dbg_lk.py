s = open('/home/hatch/workspace/dropit/dropit.py', encoding='utf-8').read()
i = s.find('lkchangefolder')
seg = s[i:i + 560]
print(repr(seg))
print('---len', len(seg))
# show ord values of the first 120 chars to catch odd chars
print([hex(ord(c)) for c in seg[:60]])
