package org.gothere.yallalive.gps;
import android.Manifest;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.os.*;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.nio.charset.StandardCharsets;

public class MainActivity extends Activity {
 LiveSmoke live; TextView status, details; Button start,stop,export,clear; final Handler h=new Handler(Looper.getMainLooper());
 final Runnable refresh=new Runnable(){public void run(){update();h.postDelayed(this,2000);}};
 public void onCreate(Bundle b){
  super.onCreate(b); LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setPadding(36,44,36,28);root.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
  ScrollView scroll=new ScrollView(this);scroll.addView(root);setContentView(scroll);
  TextView title=new TextView(this);title.setText("יאללה GPS");title.setTextSize(30);title.setTextColor(0xff0b655f);root.addView(title);
  TextView intro=new TextView(this);intro.setText("ניסוי מיקום פרטי · דגימה כל 10 דקות בקירוב\nמיקום GPS מול מיקום רשת. הנתונים נשמרים רק במכשיר שלך. ניטור זה אינו משדר לשרת; בדיקת LIVE נפרדת מתחתיו.");intro.setTextSize(16);root.addView(intro);
  status=new TextView(this);status.setTextSize(22);status.setPadding(0,28,0,12);root.addView(status);
  details=new TextView(this);details.setTextSize(16);root.addView(details);
  start=button(root,"התחל ניטור");stop=button(root,"הפסק ניטור");export=button(root,"ייצא CSV");clear=button(root,"מחק את הלוג");
  start.setOnClickListener(v->{
   if(checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)!=PackageManager.PERMISSION_GRANTED){requestPermissions(new String[]{Manifest.permission.ACCESS_COARSE_LOCATION,Manifest.permission.ACCESS_FINE_LOCATION},1);return;}
   if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED){requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS},2);return;}
   startForegroundService(new Intent(this,MonitorService.class));update();
  });
  stop.setOnClickListener(v->{stopService(new Intent(this,MonitorService.class));update();});
  export.setOnClickListener(v->{Intent i=new Intent(Intent.ACTION_CREATE_DOCUMENT);i.addCategory(Intent.CATEGORY_OPENABLE);i.setType("text/csv");i.putExtra(Intent.EXTRA_TITLE,"yalla-gps-log.csv");startActivityForResult(i,3);});
  clear.setOnClickListener(v->new AlertDialog.Builder(this).setMessage("למחוק לצמיתות את היסטוריית המיקום מהמכשיר?").setNegativeButton("ביטול",null).setPositiveButton("מחק",(d,w)->{if(!MonitorService.running){new File(getFilesDir(),MonitorService.FILE).delete();getSharedPreferences("monitor",MODE_PRIVATE).edit().remove("last").apply();update();}}).show());
  TextView note=new TextView(this);note.setPadding(0,20,0,0);note.setText("אזהרה: חריגה היא חשד בלבד, לא הוכחת שיבוש. אזור הבדיקה רחב ואינו גבול מדיני מדויק. אנדרואיד עשוי לדחות דגימות ברקע; אם המערכת מפסיקה את השירות, יש להפעיל מחדש. לא כלי בטיחות או ניווט.");root.addView(note);
  live=new LiveSmoke(this,root);
 }
 Button button(LinearLayout r,String text){Button b=new Button(this);b.setText(text);r.addView(b);return b;}
 void update(){boolean on=MonitorService.running;status.setText(on?"● ניטור פעיל":"○ ניטור כבוי");start.setEnabled(!on);stop.setEnabled(on);clear.setEnabled(!on);
  String last=getSharedPreferences("monitor",MODE_PRIVATE).getString("last","אין דגימות עדיין");File f=new File(getFilesDir(),MonitorService.FILE);
  details.setText("דגימה אחרונה (UTC):\n"+last+"\nגודל לוג: "+f.length()+" bytes");export.setEnabled(f.exists());}
 protected void onResume(){super.onResume();h.post(refresh);if(live!=null)live.onResume();}protected void onPause(){h.removeCallbacks(refresh);if(live!=null)live.onPause();super.onPause();}
 protected void onDestroy(){if(live!=null)live.close();super.onDestroy();}
 protected void onActivityResult(int req,int result,Intent data){super.onActivityResult(req,result,data);if(req==3&&result==RESULT_OK&&data!=null&&data.getData()!=null){
  try(InputStream in=new FileInputStream(new File(getFilesDir(),MonitorService.FILE));OutputStream out=getContentResolver().openOutputStream(data.getData(),"w")){
   if(out==null)throw new IOException("No output stream");byte[] buf=new byte[8192];int n;while((n=in.read(buf))!=-1)out.write(buf,0,n);Toast.makeText(this,"הקובץ יוצא",Toast.LENGTH_SHORT).show();
  }catch(IOException e){Toast.makeText(this,"הייצוא נכשל",Toast.LENGTH_LONG).show();}
 }}
}
