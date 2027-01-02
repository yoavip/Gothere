package org.gothere.yallalive.gps;

import android.Manifest;
import android.app.*;
import android.content.pm.PackageManager;
import android.location.Location;
import android.location.LocationManager;
import android.os.*;
import android.text.InputType;
import android.widget.*;
import org.json.JSONObject;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.UUID;
import java.util.concurrent.Executors;
import java.util.concurrent.ExecutorService;
import javax.net.ssl.HttpsURLConnection;

/** Deliberately small, foreground-only pilot. Token remains in RAM; no automatic GPS upload. */
final class LiveSmoke {
 static final String BASE="https://databus-mcp.onrender.com/api/v1/live/";
 final MainActivity a;
 final TextView state;
 final EditText credential, line, bus;
 final Button connect, disconnect, locate, board, alight, synthetic;
 final ExecutorService sends=Executors.newSingleThreadExecutor();
 volatile String token;
 volatile HttpsURLConnection active;
 volatile int generation;
 CancellationSignal gps;
 final Handler main=new Handler(Looper.getMainLooper());
 boolean sending, closed;
 LiveSmoke(MainActivity a,LinearLayout root){
  this.a=a;
  TextView heading=new TextView(a);heading.setText("יאללה LIVE — בדיקת תקשורת");heading.setTextSize(22);root.addView(heading);
  TextView note=new TextView(a);note.setText("הדבק device_token שהונפק עבורך. הטוקן בזיכרון בלבד. בדיקת GPS המקומית נשארת פרטית. רק לחיצה על כפתור שולחת אירוע לגוזר.");root.addView(note);
  credential=new EditText(a);credential.setHint("Device token (לא מפתח Admin)");credential.setSingleLine(true);credential.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);credential.setSaveEnabled(false);root.addView(credential);
  state=new TextView(a);state.setText("לא מחובר");root.addView(state);
  connect=a.button(root,"התחבר להתראות");disconnect=a.button(root,"התנתק");
  line=new EditText(a);line.setSingleLine(true);line.setHint("מספר קו (אופציונלי)");root.addView(line);
  bus=new EditText(a);bus.setSingleLine(true);bus.setHint("מספר אוטובוס (אופציונלי)");root.addView(bus);
  synthetic=a.button(root,"שלח אירוע בדיקה (ללא מיקום)");
  locate=a.button(root,"שלח מיקום GPS נוכחי");
  board=a.button(root,"עליתי לאוטובוס");alight=a.button(root,"ירדתי מהאוטובוס");
  connect.setOnClickListener(v->{
   String t=credential.getText().toString().trim();
   if(!t.matches("[A-Za-z0-9_-]{43}")){show("נדרש device_token תקין");return;}
   if(Build.VERSION.SDK_INT>=33&&a.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED){a.requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS},11);show("אשר התראות ואז התחבר שוב");return;}
   token=t;credential.setText("");onResume();update();
  });
  disconnect.setOnClickListener(v->{stopStream();token=null;if(gps!=null){gps.cancel();gps=null;}show("מנותק");update();});
  synthetic.setOnClickListener(v->send("boarded",null,true));
  board.setOnClickListener(v->send("boarded",null,false));alight.setOnClickListener(v->send("alighted",null,false));locate.setOnClickListener(v->sample());
  a.getSystemService(NotificationManager.class).createNotificationChannel(new NotificationChannel("live-smoke","יאללה LIVE",NotificationManager.IMPORTANCE_HIGH));
  update();
 }
 void show(String text){if(!closed)state.setText(text);}
 void update(){boolean has=token!=null;connect.setEnabled(!has);disconnect.setEnabled(has);for(Button b:new Button[]{synthetic,locate,board,alight})b.setEnabled(has&&!sending&&gps==null);}
 void onResume(){if(token==null||closed||active!=null)return;final int g=++generation;final String t=token;new Thread(()->stream(g,t),"Yalla-SSE").start();show("מתחבר לגוזר…");}
 void onPause(){stopStream();if(gps!=null){gps.cancel();gps=null;}update();}
 void close(){closed=true;stopStream();token=null;if(gps!=null)gps.cancel();sends.shutdownNow();}
 void stopStream(){generation++;HttpsURLConnection c=active;active=null;if(c!=null)c.disconnect();}
 boolean visible(int g,String t){return !closed&&generation==g&&t.equals(token);}
 void status(int g,String t,String text){main.post(()->{if(visible(g,t))show(text);});}
 HttpsURLConnection open(String endpoint,String t,String method,int timeout)throws IOException{
  HttpsURLConnection c=(HttpsURLConnection)new URL(BASE+endpoint).openConnection();
  c.setInstanceFollowRedirects(false);c.setConnectTimeout(15000);c.setReadTimeout(timeout);c.setRequestMethod(method);c.setRequestProperty("Authorization","Bearer "+t);c.setUseCaches(false);return c;
 }
 JSONObject post(String endpoint,String t,JSONObject payload)throws Exception{
  HttpsURLConnection c=open(endpoint,t,"POST",20000);
  try{c.setDoOutput(true);c.setRequestProperty("Content-Type","application/json");byte[] bytes=payload.toString().getBytes(StandardCharsets.UTF_8);c.setFixedLengthStreamingMode(bytes.length);
   try(OutputStream out=c.getOutputStream()){out.write(bytes);}
   int code=c.getResponseCode();if(code!=200)throw new IOException("HTTP "+code);
   try(InputStream in=c.getInputStream()){ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] b=new byte[512];int n;while((n=in.read(b))!=-1){out.write(b,0,n);if(out.size()>8192)throw new IOException("large response");}return new JSONObject(out.toString("UTF-8"));}
  }finally{c.disconnect();}
 }
 void stream(int g,String t){
  int delay=1000;
  while(visible(g,t)){
   HttpsURLConnection c=null;
   try{c=open("notifications/stream",t,"GET",35000);if(!visible(g,t))return;active=c;c.setRequestProperty("Accept","text/event-stream");int code=c.getResponseCode();
    if(code==401){main.post(()->{if(visible(g,t)){token=null;stopStream();show("הטוקן פג או אינו תקין. יש להנפיק מחדש.");update();}});return;}
    if(code!=200)throw new IOException("HTTP "+code);
    status(g,t,"מחובר לגוזר · SSE פעיל");delay=1000;
    try(BufferedReader in=new BufferedReader(new InputStreamReader(c.getInputStream(),StandardCharsets.UTF_8))){
     String s;while(visible(g,t)&&(s=in.readLine())!=null){if(s.length()>8192)throw new IOException("large SSE");if(s.startsWith("data: ")){JSONObject n=new JSONObject(s.substring(6));String id=n.getString("notification_id"),text=n.getString("text");main.post(()->{if(visible(g,t))receive(t,id,text);});}}
    }
   }catch(Exception e){status(g,t,"חיבור SSE מנותק; מנסה שוב");}
   finally{if(c!=null)c.disconnect();if(active==c)active=null;}
   if(!visible(g,t))return;try{Thread.sleep(delay);}catch(InterruptedException ignored){return;}delay=Math.min(delay*2,15000);
  }
 }
 void receive(String t,String id,String text){
  if(Build.VERSION.SDK_INT>=33&&a.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED){show("התקבלה הודעה אך אין הרשאת התראות; לא נשלח ACK");return;}
  if(!a.getSystemService(NotificationManager.class).areNotificationsEnabled()||a.getSystemService(NotificationManager.class).getNotificationChannel("live-smoke").getImportance()==NotificationManager.IMPORTANCE_NONE){show("ההתראות חסומות; לא נשלח ACK");return;}
  Notification n=new Notification.Builder(a,"live-smoke").setSmallIcon(android.R.drawable.ic_dialog_info).setContentTitle("יאללה LIVE").setContentText(text).setStyle(new Notification.BigTextStyle().bigText(text)).setOnlyAlertOnce(true).setAutoCancel(true).build();
  a.getSystemService(NotificationManager.class).notify(id,20,n);show("התקבלה התראה: "+text);
  sends.execute(()->{try{post("notifications/ack",t,new JSONObject().put("notification_id",id));}catch(Exception e){main.post(()->show("ההתראה הוצגה אך ACK נכשל"));}});
 }
 void sample(){
  if(token==null||sending||gps!=null)return;
  if(a.checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)!=PackageManager.PERMISSION_GRANTED){a.requestPermissions(new String[]{Manifest.permission.ACCESS_COARSE_LOCATION,Manifest.permission.ACCESS_FINE_LOCATION},12);show("אשר מיקום מדויק ואז לחץ שוב");return;}
  final CancellationSignal request=new CancellationSignal();gps=request;update();show("ממתין למיקום GPS…");
  main.postDelayed(()->{if(gps==request){gps=null;request.cancel();show("לא התקבל מיקום GPS");update();}},20000);
  try{a.getSystemService(LocationManager.class).getCurrentLocation(LocationManager.GPS_PROVIDER,request,a.getMainExecutor(),l->{if(gps!=request)return;gps=null;if(l==null){show("אין מיקום GPS");update();return;}send("location",l,false);});}
  catch(Exception e){gps=null;request.cancel();show("GPS לא זמין");update();}
 }
 void send(String type,Location location,boolean test){
  final String t=token;if(t==null||sending)return;final JSONObject body=new JSONObject();
  try{
   body.put("event_id",UUID.randomUUID().toString()).put("type",type).put("timestamp",Instant.now().toString());
   if(test)body.put("line_number","SMOKE");
   else if(!type.equals("location")){
    String ln=line.getText().toString().trim(),bn=bus.getText().toString().trim();
    for(String value:new String[]{ln,bn})if(!value.isEmpty()&&!value.matches("[A-Za-z0-9_-]{1,64}"))throw new IllegalArgumentException();
    if(!ln.isEmpty())body.put("line_number",ln);if(!bn.isEmpty())body.put("bus_number",bn);
   }
   if(location!=null){JSONObject l=new JSONObject().put("latitude",location.getLatitude()).put("longitude",location.getLongitude());if(location.hasAccuracy())l.put("accuracy_m",location.getAccuracy());body.put("location",l).put("timestamp",Instant.ofEpochMilli(location.getTime()).toString());}
  }catch(Exception e){show("נתוני אירוע לא תקינים");update();return;}
  sending=true;update();show("שולח אירוע…");
  sends.execute(()->{String result;try{JSONObject out=post("events",t,body);if(!body.getString("event_id").equals(out.optString("event_id")))throw new IOException("bad acknowledgement");result="גוזר אישר קבלת אירוע: "+type;}catch(Exception e){result="שליחת אירוע לא אומתה; אין אישור מהשרת";}final String answer=result;main.post(()->{sending=false;if(t.equals(token))show(answer);update();});});
 }
}
