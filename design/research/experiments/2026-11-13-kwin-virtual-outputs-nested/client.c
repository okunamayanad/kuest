#define _POSIX_C_SOURCE 200809L
#include <wayland-client.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <poll.h>
#include <time.h>
#include "cast.h"
#include "fake.h"
static struct wl_display *d;
static struct zkde_screencast_unstable_v1 *cast;
static struct org_kde_kwin_fake_input *fake;
static struct zkde_screencast_stream_unstable_v1 *streams[256];
static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec+t.tv_nsec/1e9;}
static void closed(void *p,struct zkde_screencast_stream_unstable_v1*s){printf("closed %ld %.9f\n",(long)p,now());}
static void created(void*p,struct zkde_screencast_stream_unstable_v1*s,uint32_t n){printf("created %ld %u %.9f\n",(long)p,n,now());}
static void failed(void*p,struct zkde_screencast_stream_unstable_v1*s,const char*e){printf("failed %ld %s\n",(long)p,e);}
static void serial(void*p,struct zkde_screencast_stream_unstable_v1*s,uint32_t h,uint32_t l){}
static const struct zkde_screencast_stream_unstable_v1_listener listener={closed,created,failed,serial};
static void global(void*p,struct wl_registry*r,uint32_t n,const char*i,uint32_t v){
 if(!strcmp(i,"zkde_screencast_unstable_v1"))cast=wl_registry_bind(r,n,&zkde_screencast_unstable_v1_interface,v<5?v:5);
 if(!strcmp(i,"org_kde_kwin_fake_input"))fake=wl_registry_bind(r,n,&org_kde_kwin_fake_input_interface,v<6?v:6);
}
static void removed(void*p,struct wl_registry*r,uint32_t n){}
int main(void){setvbuf(stdout,NULL,_IOLBF,0);d=wl_display_connect(NULL);if(!d)return 2;struct wl_registry*r=wl_display_get_registry(d);struct wl_registry_listener l={global,removed};wl_registry_add_listener(r,&l,NULL);wl_display_roundtrip(d);if(!cast){puts("NO_CAST");return 3;}if(fake)org_kde_kwin_fake_input_authenticate(fake,"Kuest experiment","Authorized virtual output cursor experiment");wl_display_roundtrip(d);puts("ready");
 char line[512],cmd[32],arg[256];int id,w,h;double x,y;
 while(1){wl_display_dispatch_pending(d);wl_display_flush(d);struct pollfd f[2]={{wl_display_get_fd(d),POLLIN,0},{0,POLLIN,0}};if(poll(f,2,-1)<0)break;if(f[0].revents&POLLIN)if(wl_display_dispatch(d)<0)break;if(f[1].revents&POLLIN){if(!fgets(line,sizeof(line),stdin))break;
 if(sscanf(line,"%31s",cmd)!=1)continue;
 if(!strcmp(cmd,"quit"))break;
 if(sscanf(line,"add %d %255s %d %d",&id,arg,&w,&h)==4){streams[id]=zkde_screencast_unstable_v1_stream_virtual_output(cast,arg,w,h,wl_fixed_from_int(1),1);zkde_screencast_stream_unstable_v1_add_listener(streams[id],&listener,(void*)(long)id);}
 else if(sscanf(line,"window %d %255s",&id,arg)==2){streams[id]=zkde_screencast_unstable_v1_stream_window(cast,arg,1);zkde_screencast_stream_unstable_v1_add_listener(streams[id],&listener,(void*)(long)id);}
 else if(sscanf(line,"del %d",&id)==1&&streams[id]){zkde_screencast_stream_unstable_v1_close(streams[id]);streams[id]=NULL;wl_display_roundtrip(d);printf("deleted %d %.9f\n",id,now());}
 else if(sscanf(line,"abs %lf %lf",&x,&y)==2&&fake){org_kde_kwin_fake_input_pointer_motion_absolute(fake,wl_fixed_from_double(x),wl_fixed_from_double(y));wl_display_roundtrip(d);puts("moved");}
 else if(sscanf(line,"rel %lf %lf",&x,&y)==2&&fake){org_kde_kwin_fake_input_pointer_motion(fake,wl_fixed_from_double(x),wl_fixed_from_double(y));wl_display_roundtrip(d);puts("moved");}
 }}wl_display_disconnect(d);return 0;}
