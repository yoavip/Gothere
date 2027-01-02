package org.gothere.yallalive.gps;
public class CheckTest {
 static void expect(String wanted,String got){if(!wanted.equals(got))throw new AssertionError(wanted+" != "+got);}
 public static void main(String[] args){
  expect("PLAUSIBLE",Check.classify(32.7,35.4,10,3,true,32.7,35.4,100));
  expect("OUTSIDE_REGION",Check.classify(33.89,35.50,10,3,false,0,0,0));
  expect("PROVIDER_DISAGREEMENT",Check.classify(32.7,35.4,10,3,true,31.7,35.4,100));
  expect("LOW_ACCURACY",Check.classify(32.7,35.4,1500,3,false,0,0,0));
  expect("UNKNOWN",Check.classify(32.7,35.4,10,100,false,0,0,0));
  expect("UNKNOWN",Check.classify(Double.NaN,35.4,10,3,false,0,0,0));
  System.out.println("6 classifier cases passed");
 }
}
