from twin.battery import capacity_wh
assert capacity_wh({})==480
assert capacity_wh({'battery':375})==375
assert capacity_wh({'rover':{'battery_wh':620}})==620
for invalid in (0,-1,float('nan')):
 try:capacity_wh({'battery_wh':invalid})
 except ValueError:continue
 raise AssertionError(invalid)
