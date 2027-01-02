package org.gothere.yallalive.gps;
final class Check {
 static boolean valid(double lat,double lon) { return Double.isFinite(lat)&&Double.isFinite(lon)&&Math.abs(lat)<=90&&Math.abs(lon)<=180; }
 // Conservative regional rectangle, NOT a geopolitical boundary.
 static boolean outside(double lat,double lon) { return lat<29.35 || lat>33.45 || lon<34.10 || lon>36.00; }
 static double distance(double a,double b,double c,double d) {
  double p=Math.toRadians(c-a),q=Math.toRadians(d-b);
  double h=Math.sin(p/2)*Math.sin(p/2)+Math.cos(Math.toRadians(a))*Math.cos(Math.toRadians(c))*Math.sin(q/2)*Math.sin(q/2);
  return 6371000*2*Math.asin(Math.sqrt(Math.min(1,h)));
 }
 static String classify(double lat,double lon,double accuracy,double ageSeconds,boolean networkAvailable,double nlat,double nlon,double nacc) {
  if (!valid(lat,lon)||!Double.isFinite(accuracy)||accuracy<0||ageSeconds<0||ageSeconds>90) return "UNKNOWN";
  if (outside(lat,lon)) return "OUTSIDE_REGION";
  if (accuracy>1000) return "LOW_ACCURACY";
  if (networkAvailable&&valid(nlat,nlon)&&Double.isFinite(nacc)&&nacc>=0&&nacc<=3000&&distance(lat,lon,nlat,nlon)>Math.max(5000,accuracy+nacc)) return "PROVIDER_DISAGREEMENT";
  return "PLAUSIBLE";
 }
}
