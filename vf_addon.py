from pathlib import Path

J = Path("app/src/main/java/com/vanya/vanyafit")

def patch(path, anchor, text, after=False):
    s = path.read_text(encoding="utf-8")
    if anchor not in s:
        raise SystemExit(f"ERROR: не найдено в {path.name}: {anchor}")
    s = s.replace(anchor, anchor + text if after else text + anchor, 1)
    path.write_text(s, encoding="utf-8")

m = Path("app/src/main/AndroidManifest.xml")
patch(m, "<application", '''<uses-permission android:name="android.permission.SYSTEM_ALERT_WINDOW"/>
<uses-permission android:name="android.permission.FOREGROUND_SERVICE"/>
<uses-permission android:name="android.permission.FOREGROUND_SERVICE_SPECIAL_USE"/>
''')
patch(m, '<receiver android:name=".SetReceiver"', '''<service android:name=".RestService" android:exported="false" android:foregroundServiceType="specialUse">
<property android:name="android.app.PROPERTY_SPECIAL_USE_FGS_SUBTYPE" android:value="workout rest timer"/>
</service>
''')

(J / "RestService.java").write_text('''package com.vanya.vanyafit;

import android.app.*;
import android.content.*;
import android.graphics.PixelFormat;
import android.graphics.drawable.GradientDrawable;
import android.os.*;
import android.provider.Settings;
import android.view.*;
import android.widget.*;

public class RestService extends Service {
    static RestService self;
    static long until;
    static boolean visible = true;
    private final Handler h = new Handler(Looper.getMainLooper());
    private WindowManager wm;
    private LinearLayout box;
    private TextView time, done;
    private boolean resting;

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            long left = (until - System.currentTimeMillis() + 999) / 1000;
            boolean now = left > 0;
            if (resting && !now) ((Vibrator) getSystemService(VIBRATOR_SERVICE))
                    .vibrate(VibrationEffect.createWaveform(new long[]{0, 300, 120, 300}, -1));
            resting = now;
            bubble(!visible && Settings.canDrawOverlays(RestService.this));
            if (box != null) {
                time.setText(now ? String.format("%d:%02d", left / 60, left % 60) : "Работаем");
                done.setText(now ? "Пропустить" : "Подход готов");
            }
            h.postDelayed(this, 500);
        }
    };

    private TextView label(int size, int color) {
        TextView t = new TextView(this);
        t.setTextSize(size);
        t.setTextColor(color);
        t.setGravity(Gravity.CENTER);
        t.setPadding(36, 18, 36, 18);
        return t;
    }

    private void bubble(boolean show) {
        if (!show) {
            if (box != null) { wm.removeView(box); box = null; }
            return;
        }
        if (box != null) return;
        box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(0xEE000000);
        bg.setCornerRadius(48);
        bg.setStroke(4, 0xFFFF7A1A);
        box.setBackground(bg);
        time = label(26, 0xFFFFFFFF);
        done = label(14, 0xFFFF9B54);
        box.addView(time);
        box.addView(done);
        final WindowManager.LayoutParams p = new WindowManager.LayoutParams(-2, -2,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE, PixelFormat.TRANSLUCENT);
        p.gravity = Gravity.TOP | Gravity.START;
        p.x = 24;
        p.y = 220;
        done.setOnClickListener(v -> {
            if (MainActivity.instance != null) MainActivity.instance.fromNotification();
        });
        // Таймер: потяни, чтобы подвинуть; нажми, чтобы вернуться в приложение.
        time.setOnTouchListener(new View.OnTouchListener() {
            float x, y; int px, py; boolean moved;
            @Override public boolean onTouch(View v, MotionEvent e) {
                if (e.getAction() == MotionEvent.ACTION_DOWN) {
                    x = e.getRawX(); y = e.getRawY(); px = p.x; py = p.y; moved = false;
                } else if (e.getAction() == MotionEvent.ACTION_MOVE) {
                    float dx = e.getRawX() - x, dy = e.getRawY() - y;
                    if (Math.abs(dx) + Math.abs(dy) > 20) moved = true;
                    p.x = px + (int) dx; p.y = py + (int) dy;
                    if (box != null) wm.updateViewLayout(box, p);
                } else if (e.getAction() == MotionEvent.ACTION_UP && !moved) {
                    startActivity(new Intent(RestService.this, MainActivity.class)
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
                }
                return true;
            }
        });
        wm.addView(box, p);
    }

    @Override public void onCreate() {
        super.onCreate();
        self = this;
        wm = (WindowManager) getSystemService(WINDOW_SERVICE);
        ((NotificationManager) getSystemService(NOTIFICATION_SERVICE)).createNotificationChannel(
                new NotificationChannel("rest", "Таймер отдыха", NotificationManager.IMPORTANCE_LOW));
        startForeground(6, new Notification.Builder(this, "rest").setSmallIcon(R.drawable.ic_stat)
                .setContentTitle("Тренировка идёт").setContentText("Таймер отдыха работает").build());
        h.post(tick);
    }

    @Override public int onStartCommand(Intent i, int f, int id) { return START_NOT_STICKY; }
    @Override public IBinder onBind(Intent i) { return null; }

    @Override public void onDestroy() {
        h.removeCallbacks(tick);
        bubble(false);
        self = null;
        super.onDestroy();
    }
}
''', encoding="utf-8")

main = J / "MainActivity.java"
patch(main, "super.onResume();", "\nRestService.visible = true;", after=True)
patch(main, "super.onPause();", "RestService.visible = false;\n")
patch(main, "instance = null;", "stopService(new Intent(this, RestService.class));\n")
patch(main, "@JavascriptInterface public void openNotificationSettings()", '''@JavascriptInterface public void rest(boolean active, double until) {
    handler.post(() -> {
        RestService.until = (long) until;
        Intent i = new Intent(MainActivity.this, RestService.class);
        try {
            if (!active) stopService(i);
            else if (RestService.self == null) startForegroundService(i);
        } catch (Exception ignored) {}
    });
}
@JavascriptInterface public boolean canFloat() {
    if (Settings.canDrawOverlays(MainActivity.this)) return true;
    handler.post(() -> startActivity(new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
            Uri.parse("package:" + getPackageName()))));
    return false;
}
''')

addon = r'''<style>
[onclick*="launchNativeApp"]{display:none!important}
.vf-map svg{width:100%;max-height:330px}
button.vf-add{margin-bottom:12px}
.vf-map .chips{margin-top:8px}
</style>
<script>
(function(){
var N=window.VanyaFitNative||{},$=function(i){return document.getElementById(i);};
var NAMES={chest:'Грудь',back:'Спина',delts:'Плечи',bi:'Бицепс',tri:'Трицепс',abs:'Пресс',low:'Поясница',glutes:'Ягодицы',quads:'Квадрицепс',hams:'Задняя бедра',calves:'Икры'};
var MAP={bench_bar:{chest:1,tri:.5,delts:.5},bench_inc:{chest:1,delts:.5,tri:.5},pec_deck:{chest:1},row_cable:{back:1,bi:.5},row_db:{back:1,bi:.5},lat_pull:{back:1,bi:.5},face_pull:{delts:1,back:.5},lat_raise:{delts:1},smith_press:{delts:1,tri:.5},tri_push:{tri:1},bi_curl:{bi:1},hang_core:{abs:1,low:.5},wall_sit:{quads:1},box_jump:{quads:1,glutes:.5,calves:.5},med_jump:{quads:1,glutes:.5,calves:.5},approach_jump:{quads:1,glutes:.5,calves:1},back_squat:{quads:1,glutes:1,low:.5},hip_thrust:{glutes:1,hams:.5},leg_press:{quads:1,glutes:.5},leg_curl:{hams:1},calf_raise:{calves:1}};
/* левая половина тела, правая отражается */
var BODY='M60 30H54L53 38C47 42 40 42 35 46C28 48 25 56 25 64L21 88L16 106L11 130L9 142L15 145L20 133L27 108L32 92L38 70L43 92C44 102 43 108 41 118C37 134 36 152 40 176L42 186C39 200 40 212 45 232L41 244H54V230C58 212 58 198 55 186L57 166L60 132Z';
var DELT='M42 45C31 44 26 53 27 66C34 63 40 57 44 48Z',ARM='M23 94L14 127L19 130L30 98Z';
var FRONT=[['delts',DELT],['chest','M59 49C52 45 45 46 42 52C38 62 43 72 51 72C56 72 59 69 59 67Z'],['bi','M31 66C27 71 24 81 25 89C30 91 34 83 36 73C37 66 34 63 31 66Z'],['',ARM],['abs','M52 75H59V83H51ZM51 85H59V94H51ZM52 96H59V113L53 107Z'],['','M43 75L49 77L50 106L44 112C46 100 45 88 43 75Z'],['quads','M44 121C38 137 37 158 44 178L49 180C46 160 45 140 44 121ZM47 122C47 142 48 163 52 178C57 176 58 160 58 134Z'],['calves','M43 189C40 200 42 212 47 223C47 211 47 199 43 189ZM53 189C50 198 50 210 51 220C55 210 56 198 53 189Z']];
var BACK=[['back','M59 37L53 41L43 45C50 50 55 60 59 74ZM42 57C39 68 45 84 52 96L59 92V78C55 65 49 57 42 57Z'],['delts',DELT],['tri','M32 66C27 70 24 81 24 91C30 93 35 82 37 71C37 65 34 63 32 66Z'],['',ARM],['low','M53 99L59 95V113L51 111Z'],['glutes','M59 115C50 112 43 118 42 129C44 139 53 141 59 135Z'],['hams','M43 142C39 156 41 169 45 181L49 179L50 143ZM52 143L51 179L55 178C58 166 59 152 58 140Z'],['calves','M45 188C39 195 39 208 47 220C50 213 50 199 45 188ZM52 188C50 199 50 212 51 220C56 210 58 197 52 188Z']];
var mode='week';
function weekStart(){var d=new Date();d.setDate(d.getDate()-(d.getDay()+6)%7);return dayKey(d);}
function load(m){
  var from=weekStart(),last='',o={};
  if(m!=='week')Object.keys(S.hist).forEach(function(id){S.hist[id].forEach(function(e){if(e.d>last)last=e.d;});});
  Object.keys(S.hist).forEach(function(id){var ex=findEx(id);if(!ex)return;var w=MAP[detectArtType(ex.name,ex.art,ex.id)]||{};
    S.hist[id].forEach(function(e){if(m==='week'?e.d<from:e.d!==last)return;for(var k in w)o[k]=(o[k]||0)+w[k]*e.sets.length;});});
  return {o:o,date:last};
}
function body(list,o,dx,max){
  var half='<path d="'+BODY+'" fill="#3a3a40"/>'+list.map(function(p){var v=o[p[0]]||0;return '<path d="'+p[1]+'" fill="'+(v?'#ff2a2a':'#77777f')+'" fill-opacity="'+(v?Math.min(1,.6+v/max*.4):1)+'" stroke="#151517" stroke-width=".8"/>';}).join('');
  return '<g transform="translate('+dx+')"><ellipse cx="60" cy="18" rx="10" ry="13" fill="#55555c"/>'+half+'<g transform="matrix(-1 0 0 1 120 0)">'+half+'</g></g>';
}
function mapHtml(m){
  var r=load(m),o=r.o,max=m==='week'?10:5;
  var chips=Object.keys(o).sort(function(a,b){return o[b]-o[a];}).map(function(k){return '<span class="chip">'+NAMES[k]+' '+Math.round(o[k]*10)/10+'</span>';}).join('');
  return '<svg viewBox="0 0 250 248" role="img" aria-label="Карта мышц, спереди и сзади">'+body(FRONT,o,0,max)+body(BACK,o,130,max)+'</svg>'
    +(chips?'<div class="muted">Подходы по мышцам'+(m!=='week'?', '+fmtShortDate(r.date):' за неделю')+'</div><div class="chips">'+chips+'</div>':'<div class="muted">Отметь подход, и мышцы загорятся.</div>');
}
function tiktok(){if(!N.canFloat){toast('Окно работает только в APK');return;}if(N.canFloat()){if(!S.gym.workoutStart)startWorkout();sent='';sync();N.openTikTok();}else toast('Разреши показ поверх приложений и нажми ещё раз');}
var base=window.renderGym;
window.renderGym=function(){
  var el=$('gymTab');[].forEach.call(el.querySelectorAll('.vf-add'),function(n){n.remove();});
  base.apply(this,arguments);
  var c=document.createElement('div');c.className='card vf-map vf-add';
  c.innerHTML='<div class="btn-row"><button class="chip '+(mode==='week'?'active':'')+'" data-m="week">Неделя</button><button class="chip '+(mode==='last'?'active':'')+'" data-m="last">Тренировка</button></div>'+mapHtml(mode);
  var t=document.createElement('button');t.className='btn wide vf-add';t.textContent='TikTok с таймером';t.onclick=tiktok;
  el.insertBefore(c,el.firstChild);el.insertBefore(t,c);
  [].forEach.call(c.querySelectorAll('[data-m]'),function(b){b.onclick=function(){mode=b.getAttribute('data-m');window.renderGym();};});
};
/* кнопка TikTok и на экране погружения */
var dive=$('vfDive');
if(dive)new MutationObserver(function(){var top=dive.querySelector('.top');if(top&&!top.querySelector('.vf-tt')){var b=document.createElement('button');b.className='vf-pill vf-tt';b.textContent='TikTok';b.onclick=tiktok;top.insertBefore(b,top.lastChild);}}).observe(dive,{childList:true,subtree:true});
/* нативный таймер */
var sent='';
function sync(){var g=S.gym,a=!!g.workoutStart,u=g.restUntil>Date.now()?g.restUntil:0,k=a+':'+u;if(k!==sent&&N.rest){sent=k;N.rest(a,u);}}
setInterval(sync,500);
var notif=window.vfNotifDone;
if(notif)window.vfNotifDone=function(){notif();sync();};
/* отчёт тренеру и разбор */
var stop=window.stopWorkout;
window.stopWorkout=function(){
  var g=S.gym,day=g.days.find(function(d){return d.id===g.activeDay;})||getNearestGymDay();
  syncHist(g.setsDate);
  var lines=day.exercises.map(function(ex){var h=S.hist[ex.id]||[],cur=h.filter(function(e){return e.d===g.setsDate;})[0];if(!cur)return '';
    var prev=h.filter(function(e){return e.d<g.setsDate;}).pop();
    return ex.name+': '+setsText(cur)+' из '+ex.sets+' подх.'+(prev?' (прошлый раз '+setsText(prev)+')':'');}).filter(Boolean);
  var min=Math.round((Date.now()-g.workoutStart)/60000),before=S.coach.length;
  stop.apply(this,arguments);
  S.coach.length=before;sync();
  if(!lines.length){save();renderCoach();return;}
  var text='Отчёт о тренировке «'+day.title+'», '+min+' мин.\n'+lines.join('\n')+'\nРазбери: что выросло, что просело, что сделать в следующий раз.';
  sendCoach(text);
  if(S.coach.length===before){S.coach.push({role:'user',text:text});save();renderCoach();toast('Тренер занят, отправь разбор ещё раз позже');}
  setTimeout(function(){openModal('<h3>Сегодня работали</h3><div class="vf-map">'+mapHtml('last')+'</div><button class="btn wide" onclick="closeModal()">К разбору тренера</button>');},200);
};
renderGym();
})();
</script>
'''
p = Path("app/src/main/assets/index.html")
h = p.read_text(encoding="utf-8")
i = h.rfind("</body>")
assert i > 0
p.write_text(h[:i] + addon + h[i:], encoding="utf-8")
print("vf_addon: готово")
