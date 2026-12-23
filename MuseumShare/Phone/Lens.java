package org.museum.lens;

import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.*;
import android.hardware.Camera;
import android.net.Uri;
import android.os.Bundle;
import android.view.*;
import android.widget.*;
import java.net.URL;
import android.webkit.*;
import android.print.PrintManager;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.concurrent.*;

@SuppressWarnings("deprecation")
public class Lens extends Activity {
    static final String CAMERA=android.Manifest.permission.CAMERA;
    static final int GREEN=0xff103c35, GOLD=0xfff4d39a, WHITE=0xfffaf6ee;
    final ExecutorService worker=Executors.newSingleThreadExecutor();
    LinearLayout page;
    TextView status;
    TextureView preview;
    // Open, preview, decode and release on the same looper, even on slow devices.
    final android.os.HandlerThread cameraThread=new android.os.HandlerThread("MuseumCamera");
    android.os.Handler cameraHandler;
    Camera camera;
    volatile int session;
    boolean opening;
    boolean active, scanning, asked;
    int generation;
    String server;

    int dp(int n){ return Math.round(n*getResources().getDisplayMetrics().density); }
    void add(View v,int height,float weight){
        page.addView(v,new LinearLayout.LayoutParams(-1,height,weight));
    }
    TextView label(String s,int size,int color){
        TextView t=new TextView(this);
        t.setText(s); t.setTextSize(size); t.setTextColor(color); t.setGravity(Gravity.CENTER);
        t.setPadding(dp(6),dp(8),dp(6),dp(8)); add(t,-2,0);
        return t;
    }
    void button(String s,Runnable action){
        TextView v=label(s,16,GOLD);
        v.setMinHeight(dp(48)); v.setOnClickListener(x->action.run());
    }
    void reset(){
        generation++; release();
        page=new LinearLayout(this); page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(18),dp(10),dp(18),dp(12)); page.setBackgroundColor(GREEN);
        setContentView(page);
        label("M U S E U M    /    G U I D E",13,GOLD);
    }
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        cameraThread.start();
        cameraHandler=new android.os.Handler(cameraThread.getLooper());
        getWindow().setStatusBarColor(GREEN);
        server=getPreferences(0).getString("host","");
        dashboard();
    }

    WebView web;
    PermissionRequest permission;
    ValueCallback<Uri[]> picker;
    String download;
    static final int LIVE=1, WEB_CAMERA=2, PICK=3, SAVE=4, PHOTO=5;

    boolean trusted(Uri uri){
        return uri!=null && server.equals(uri.getScheme()+"://"+uri.getAuthority());
    }
    void home(){
        release(); generation++; scanning=false;
        setContentView(web);
    }
    void dashboard(){
        if(web!=null){ web.stopLoading(); web.destroy(); }
        web=new WebView(this);
        web.setBackgroundColor(GREEN);
        WebSettings settings=web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setUserAgentString(settings.getUserAgentString()+" MuseumLens/2");
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView view,WebResourceRequest req){
                Uri uri=req.getUrl();
                if(!trusted(uri))return true;
                String path=uri.getPath();
                if(!path.startsWith("/_lens/"))return false;
                if(!req.isForMainFrame() || !trusted(Uri.parse(view.getUrl())))return true;
                if(path.equals("/_lens/scan")){asked=false;scanner();}
                else if(path.equals("/_lens/settings"))input(true);
                else if(path.equals("/_lens/manual"))input(false);
                else if(path.matches("/_lens/print/[A-Za-z0-9_-]+"))printCard(uri.getLastPathSegment());
                return true;
            }
            @Override public void onReceivedError(WebView v,WebResourceRequest req,WebResourceError err){
                if(!req.isForMainFrame() || web!=v)return;
                reset();
                label("Museum Guide",30,WHITE);
                label("Could not reach the museum. Check Wi-Fi and the server address.",17,WHITE);
                button("Try again",()->{home();web.loadUrl(server+"/");});
                button("Server settings",()->input(true));
                button("Scan QR code",Lens.this::scanner);
            }
        });
        web.setWebChromeClient(new WebChromeClient(){
            @Override public void onPermissionRequest(PermissionRequest req){
                if(permission!=null || !trusted(req.getOrigin()) || !server.startsWith("https://")
                        || !java.util.Arrays.asList(req.getResources()).contains(PermissionRequest.RESOURCE_VIDEO_CAPTURE)){
                    req.deny(); return;
                }
                permission=req;
                if(checkSelfPermission(CAMERA)==PackageManager.PERMISSION_GRANTED)finishPermission(true);
                else requestPermissions(new String[]{CAMERA},WEB_CAMERA);
            }
            @Override public void onPermissionRequestCanceled(PermissionRequest req){
                if(permission==req)permission=null;
            }
            @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> result, FileChooserParams params){
                if(picker!=null)picker.onReceiveValue(null);
                picker=result;
                try{startActivityForResult(params.createIntent(),PICK);return true;}
                catch(ActivityNotFoundException e){picker=null;toast("No file picker is available.");return false;}
            }
        });
        web.setDownloadListener((url,agent,content,type,length)->{
            Uri u=Uri.parse(url);
            if(!trusted(u)||!u.getPath().matches("/api/folders/[A-Za-z0-9_-]+/qr")){
                toast("Open the museum in your browser to download this file.");return;
            }
            download=url;
            startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("image/png")
                .addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_TITLE,u.getPathSegments().get(2)+".png"),SAVE);
        });
        if(server.isEmpty()){
            reset();
            label("Connect to the museum",26,WHITE);
            label("Enter the phone URL shown by the Museum Guide launcher on the museum PC.",17,WHITE);
            button("Server settings",()->input(true));
        } else { home(); web.loadUrl(server+"/"); }
    }
    void finishPermission(boolean granted){
        PermissionRequest req=permission;permission=null;
        if(req==null)return;
        if(granted&&trusted(req.getOrigin()))req.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});
        else req.deny();
    }
    void printCard(String id){
        WebView card=new WebView(this);
        card.setWebViewClient(new WebViewClient(){
            @Override public void onPageFinished(WebView view,String url){
                PrintManager printer=(PrintManager)getSystemService(PRINT_SERVICE);
                if(printer!=null)printer.print(id,view.createPrintDocumentAdapter(id),null);
                else toast("Printing unavailable.");
            }
        });
        card.loadUrl(server+"/api/folders/"+id+"/qr");
    }
    void toast(String message){Toast.makeText(this,message,Toast.LENGTH_LONG).show();}
    void upload(){
        release();
        try{startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("image/*")
            .addCategory(Intent.CATEGORY_OPENABLE),PHOTO);}
        catch(ActivityNotFoundException e){toast("No image picker available.");}
    }
    @Override protected void onActivityResult(int code,int result,Intent intent){
        super.onActivityResult(code,result,intent);
        if(code==PICK && picker!=null){
            picker.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result,intent)); picker=null; return;
        }
        if(result!=RESULT_OK||intent==null||intent.getData()==null)return;
        Uri uri=intent.getData();
        if(code==SAVE && download!=null){
            String url=download;download=null;
            worker.execute(()->{
                try(OutputStream out=getContentResolver().openOutputStream(uri)){
                    Guide.download(url,out);
                    runOnUiThread(()->toast("QR code saved."));
                }catch(Exception e){runOnUiThread(()->toast("Could not save the QR code."));}
            });
        }else if(code==PHOTO){
            scanning=false; reset(); int ticket=generation;
            label("Reading QR code…",20,WHITE);
            worker.execute(()->{
                try{
                    BitmapFactory.Options opts=new BitmapFactory.Options();
                    opts.inJustDecodeBounds=true;
                    try(InputStream in=getContentResolver().openInputStream(uri)){BitmapFactory.decodeStream(in,null,opts);}
                    opts.inJustDecodeBounds=false;opts.inSampleSize=1;
                    while(Math.max(opts.outWidth,opts.outHeight)/opts.inSampleSize>2048)opts.inSampleSize*=2;
                    Bitmap bitmap;
                    try(InputStream in=getContentResolver().openInputStream(uri)){bitmap=BitmapFactory.decodeStream(in,null,opts);}
                    int w=bitmap.getWidth(),h=bitmap.getHeight();
                    byte[] pixels=new byte[w*h];int[] row=new int[w];
                    for(int y=0;y<h;y++){
                        bitmap.getPixels(row,0,w,0,y,w,1);
                        for(int x=0;x<w;x++)pixels[y*w+x]=(byte)Color.green(row[x]);
                    }
                    bitmap.recycle();
                    String payload=Guide.decode(pixels,w,h);
                    if(payload==null)throw new java.io.IOException();
                    runOnUiThread(()->{if(ticket==generation)lookup(payload);});
                }catch(Exception e){runOnUiThread(()->{if(ticket==generation)problem("No QR code detected. Choose a clear photo.");});}
            });
        }
    }
    @Override public void onResume(){super.onResume();active=true;start();}
    @Override public void onPause(){active=false;release();super.onPause();}
    @Override public void onDestroy(){
        generation++;release();cameraThread.quitSafely();worker.shutdownNow();finishPermission(false);
        if(picker!=null)picker.onReceiveValue(null);
        web.destroy();super.onDestroy();
    }
    @Override public void onBackPressed(){
        if(server.isEmpty())super.onBackPressed();
        else if(!web.isAttachedToWindow())home();
        else if(web.canGoBack())web.goBack();
        else super.onBackPressed();
    }
    void scanner(){
        reset(); scanning=true;
        label("Scan a folder QR",26,WHITE);
        preview=new TextureView(this);
        add(preview,0,1);
        status=label("Center the QR code in the camera",16,WHITE);
        status.setMinHeight(dp(48));
        status.setOnClickListener(v->{
            if(checkSelfPermission(CAMERA)!=PackageManager.PERMISSION_GRANTED){
                startActivity(new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS,Uri.parse("package:"+getPackageName())));
            }else start();
        });
        button("Enter folder code",()->input(false));
        button("Upload QR image",this::upload);
        button("Back to guide",this::home);
        preview.setSurfaceTextureListener(new TextureView.SurfaceTextureListener(){
            public void onSurfaceTextureAvailable(SurfaceTexture t,int w,int h){ start(); }
            public void onSurfaceTextureSizeChanged(SurfaceTexture t,int w,int h){}
            public void onSurfaceTextureUpdated(SurfaceTexture t){}
            public boolean onSurfaceTextureDestroyed(SurfaceTexture t){ if(t==preview.getSurfaceTexture()) release(); return true; }
        });
        start();
    }
    void input(boolean host){
        scanning=false; release();
        EditText edit=new EditText(this);
        edit.setSingleLine(true); edit.setHint(host?"Phone URL from the launcher":"Paste the folder link or token");
        edit.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_VARIATION_URI);
        if(host) edit.setText(server);
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle(host?"Museum PC address":"Enter folder code")
            .setView(edit).setPositiveButton(host?"Save":"Find",null).setNegativeButton("Cancel",null)
            .setOnDismissListener(d->{ if(preview!=null && preview.isAttachedToWindow()){ scanning=true; start(); } }).show();
        dialog.getButton(-1).setOnClickListener(v->{
            String value=edit.getText().toString().trim();
            if(value.isEmpty()){ edit.setError("Enter a value"); return; }
            if(host){
                try {
                    URL u=new URL(value.contains("://")?value:"http://"+value);
                    boolean lan=u.getProtocol().equals("http") && android.util.Patterns.IP_ADDRESS.matcher(u.getHost()).matches()
                        && u.getHost().matches("(10[.]|192[.]168[.]|172[.](1[6-9]|2[0-9]|3[01])[.]).*");
                    if((!lan&&!u.getProtocol().equals("https"))||u.getHost().isEmpty()||u.getUserInfo()!=null
                       ||u.getRef()!=null||u.getPort()>65535||u.getPort()==0||(!u.getFile().isEmpty()&&!u.getFile().equals("/"))) throw new Exception();
                    server=u.getProtocol()+"://"+u.getHost().toLowerCase(java.util.Locale.ROOT)
                        +(u.getPort()>0&&u.getPort()!=u.getDefaultPort()?":"+u.getPort():"");
                    getPreferences(0).edit().putString("host",server).apply();
                } catch(Exception e){ edit.setError("Enter the LAN address and port or an HTTPS origin"); return; }
                dialog.setOnDismissListener(null); dialog.dismiss(); dashboard();
            } else { dialog.setOnDismissListener(null); dialog.dismiss(); lookup(value); }
        });
    }
    @Override public void onRequestPermissionsResult(int n,String[] p,int[] r){
        if(n==WEB_CAMERA)finishPermission(r.length>0&&r[0]==PackageManager.PERMISSION_GRANTED);
        else if(n==LIVE)start();
    }
    void release(){
        ++session;opening=false;
        if(cameraHandler!=null)cameraHandler.post(this::closeCamera);
    }
    void closeCamera(){
        Camera old=camera;camera=null;
        if(old==null)return;
        try{old.stopPreview();}catch(RuntimeException ignored){}
        old.release();
    }
    void start(){
        if(!active || !scanning || opening || !preview.isAvailable())return;
        if(checkSelfPermission(CAMERA)!=PackageManager.PERMISSION_GRANTED){
            status.setText("Camera access is off. Tap for Settings or upload a QR image.");
            if(!asked){asked=true;requestPermissions(new String[]{CAMERA},LIVE);}
            return;
        }
        opening=true;
        int ticket=++session;
        int rotation=getWindowManager().getDefaultDisplay().getRotation()*90;
        SurfaceTexture surface=preview.getSurfaceTexture();
        status.setText("Starting camera…");
        status.postDelayed(()->{
            if(ticket==session && status.getText().equals("Starting camera…"))cameraError(ticket);
        },10000);
        cameraHandler.post(()->{
            if(ticket!=session)return;
            try{
                camera=Camera.open();
                if(ticket!=session){closeCamera();return;}
                Camera.Parameters p=camera.getParameters();
                Camera.Size best=null;
                for(Camera.Size size:p.getSupportedPreviewSizes()){
                    if(best==null || Math.abs(size.width-1280)<Math.abs(best.width-1280))best=size;
                }
                p.setPreviewSize(best.width,best.height);
                if(p.getSupportedFocusModes().contains("continuous-picture"))p.setFocusMode("continuous-picture");
                camera.setParameters(p);
                Camera.CameraInfo info=new Camera.CameraInfo();
                for(int index=0;index<Camera.getNumberOfCameras();index++){
                    Camera.getCameraInfo(index,info);
                    if(info.facing==Camera.CameraInfo.CAMERA_FACING_BACK)break;
                }
                int angle=(info.orientation+360-rotation)%360;
                camera.setDisplayOrientation(angle);
                float ratio=angle%180==0?(float)best.width/best.height:(float)best.height/best.width;
                camera.setPreviewTexture(surface);
                camera.setErrorCallback((error,c)->runOnUiThread(()->cameraError(ticket)));
                camera.startPreview();
                runOnUiThread(()->{
                    if(ticket!=session)return;
                    float scale=ratio*preview.getHeight()/preview.getWidth();
                    Matrix matrix=new Matrix();
                    matrix.setScale(Math.max(1,scale),Math.max(1,1/scale),preview.getWidth()/2f,preview.getHeight()/2f);
                    preview.setTransform(matrix);
                    status.setText("Center the QR code in the camera");
                });
                next(ticket,best.width,best.height);
            }catch(Exception e){
                closeCamera();
                runOnUiThread(()->cameraError(ticket));
            }
        });
    }
    void cameraError(int ticket){
        if(ticket!=session)return;
        release();
        status.setText("Camera unavailable. Tap to retry or upload a QR image.");
    }
    void next(int ticket,int width,int height){
        if(ticket!=session || camera==null)return;
        camera.setOneShotPreviewCallback((data,device)->{
            if(ticket!=session)return;
            String code=data==null?null:Guide.decode(data,width,height);
            if(code==null)cameraHandler.postDelayed(()->next(ticket,width,height),100);
            else runOnUiThread(()->{if(ticket==session)lookup(code);});
        });
    }
    void problem(String message){
        scanning=false;reset();label(message,20,WHITE);
        button("Try again",this::scanner);
        button("Upload QR image",this::upload);
        button("Server settings",()->input(true));
        button("Back to guide",this::home);
    }
    void lookup(String code){
        scanning=false;reset();int ticket=generation;
        String base=server;
        TextView finding=label("Finding folder…",22,WHITE);
        button("Cancel",this::home);
        worker.execute(()->{
            try{
                Guide item=new Guide(base,code);
                runOnUiThread(()->{
                    if(ticket!=generation)return;
                    finding.setText("Opening "+item.displayName+"…");
                    finding.postDelayed(()->{
                        if(ticket==generation){home();web.loadUrl(item.link);}
                    },220);
                });
            }catch(Exception e){
                runOnUiThread(()->{
                    if(ticket==generation)problem(e instanceof Guide.Unknown?
                        "This folder code is invalid or has expired.":"Could not load the folder. Check Wi-Fi and the server address.");
                });
            }
        });
    }
}
