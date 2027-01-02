package org.gothere.yallalive.gps;
import android.app.*;
import android.content.*;
import android.location.*;
import android.os.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Locale;

public class MonitorService extends Service {
 static final String FILE="gps-log.csv", ACTION="org.gothere.yallalive.gps.TICK";
 static volatile boolean running=false;
 static final long INTERVAL=600000;
 final Handler handler=new Handler(Looper.getMainLooper());
 LocationManager lm; AlarmManager alarms; PendingIntent tick; PowerManager.WakeLock lock;
 CancellationSignal gpsCancel, netCancel;
 Location gps, net; boolean gpsDone,netDone, sampling, receiverRegistered;
 long next; String utc; int generation;
 final BroadcastReceiver receiver=new BroadcastReceiver(){ public void onReceive(Context c,Intent i){ if(ACTION.equals(i.getAction())) begin(); }};
 final Runnable timeout=()->finish();
 public IBinder onBind(Intent i){return null;}
 public void onCreate(){
  super.onCreate(); lm=getSystemService(LocationManager.class); alarms=getSystemService(AlarmManager.class);
  NotificationManager nm=getSystemService(NotificationManager.class);
  nm.createNotificationChannel(new NotificationChannel("monitor","בדיקת GPS",NotificationManager.IMPORTANCE_LOW));
  Intent t=new Intent(ACTION).setPackage(getPackageName());
  tick=PendingIntent.getBroadcast(this,1,t,PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE);
  if(Build.VERSION.SDK_INT>=33) registerReceiver(receiver,new IntentFilter(ACTION),Context.RECEIVER_NOT_EXPORTED);
  else registerReceiver(receiver,new IntentFilter(ACTION));
  receiverRegistered=true;
 }
 Notification notification(String text){
  PendingIntent open=PendingIntent.getActivity(this,0,new Intent(this,MainActivity.class),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
  return new Notification.Builder(this,"monitor").setSmallIcon(android.R.drawable.ic_menu_mylocation).setContentTitle("יאללה GPS — בדיקת מיקום").setContentText(text).setContentIntent(open).setOngoing(true).build();
 }
 public int onStartCommand(Intent i,int f,int id){
  startForeground(1,notification("דגימה כל 10 דקות בקירוב"));
  if(!running){running=true; next=SystemClock.elapsedRealtime();begin();}
  return START_NOT_STICKY;
 }
 void schedule(){
  long now=SystemClock.elapsedRealtime(); do {next+=INTERVAL;}while(next<=now);
  alarms.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP,next,tick);
 }
 void begin(){
  if(!running||sampling)return;
  sampling=true; gps=null; net=null; gpsDone=false;netDone=false;utc=Instant.now().toString();
  int token=++generation;
  lock=getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"YallaGPS:sample");
  lock.acquire(65000);
  handler.postDelayed(timeout,55000);
  gpsCancel=new CancellationSignal();netCancel=new CancellationSignal();
  try{lm.getCurrentLocation(LocationManager.GPS_PROVIDER,gpsCancel,getMainExecutor(),l->{if(token!=generation||!sampling)return;gps=l;gpsDone=true;maybeFinish();});}catch(Exception e){gpsDone=true;}
  try{lm.getCurrentLocation(LocationManager.NETWORK_PROVIDER,netCancel,getMainExecutor(),l->{if(token!=generation||!sampling)return;net=l;netDone=true;maybeFinish();});}catch(Exception e){netDone=true;}
  maybeFinish();
 }
 void maybeFinish(){if(gpsDone&&netDone)finish();}
 static double age(Location l){return (SystemClock.elapsedRealtimeNanos()-l.getElapsedRealtimeNanos())/1e9;}
 static String fields(Location l){
  if(l==null)return ",,,";
  return String.format(Locale.US,"%.7f,%.7f,%.1f,%.1f",l.getLatitude(),l.getLongitude(),l.hasAccuracy()?l.getAccuracy():-1,age(l));
 }
 void finish(){
  if(!sampling)return;sampling=false;handler.removeCallbacks(timeout);
  gpsCancel.cancel();netCancel.cancel();
  boolean n=net!=null&&net.hasAccuracy()&&age(net)>=0&&age(net)<=90;
  String status=gps==null?"NO_GPS_FIX":Check.classify(gps.getLatitude(),gps.getLongitude(),gps.hasAccuracy()?gps.getAccuracy():-1,age(gps),n,n?net.getLatitude():0,n?net.getLongitude():0,n?net.getAccuracy():0);
  File file=new File(getFilesDir(),FILE);
  try(FileOutputStream out=new FileOutputStream(file,true)){
   if(file.length()==0)out.write(("timestamp_utc,status,gps_lat,gps_lon,gps_accuracy_m,gps_age_s,network_lat,network_lon,network_accuracy_m,network_age_s\n").getBytes(StandardCharsets.UTF_8));
   out.write((utc+","+status+","+fields(gps)+","+fields(net)+"\n").getBytes(StandardCharsets.UTF_8));
   out.getFD().sync();
  }catch(IOException e){status="LOG_WRITE_FAILED";}
  if(lock!=null&&lock.isHeld())lock.release();
  getSharedPreferences("monitor",MODE_PRIVATE).edit().putString("last",utc+"  "+status).apply();
  getSystemService(NotificationManager.class).notify(1,notification(status));
  if(running)schedule();
 }
 public void onDestroy(){
  running=false;sampling=false;handler.removeCallbacks(timeout);
  if(gpsCancel!=null)gpsCancel.cancel();if(netCancel!=null)netCancel.cancel();
  if(lock!=null&&lock.isHeld())lock.release();if(tick!=null)alarms.cancel(tick);
  if(receiverRegistered)unregisterReceiver(receiver);stopForeground(STOP_FOREGROUND_REMOVE);super.onDestroy();
 }
}
