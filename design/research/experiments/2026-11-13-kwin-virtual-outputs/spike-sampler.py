import pathlib,time,csv,os
p=pathlib.Path(__file__).resolve().parent
pid=int(os.popen('pgrep -x kwin_wayland').read());clk=os.sysconf('SC_CLK_TCK')
def cpu():
 s=pathlib.Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split();return (int(s[11])+int(s[12]))/clk
with open(p/'kwin-100ms.csv','w') as f:
 w=csv.writer(f);w.writerow(['t','kwin_cpu_pct']);last=time.monotonic();prev=cpu()
 while pathlib.Path('/proc/68830').exists():
  time.sleep(.1);t=time.monotonic();c=cpu();w.writerow([t,(c-prev)/(t-last)*100]);last=t;prev=c;f.flush()
