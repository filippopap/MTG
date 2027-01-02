import { Component, OnInit, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Studio } from '@core/services/studio.service';

@Component({selector:'studio-account-profile',standalone:true,imports:[FormsModule],templateUrl:'./profile.component.html'})
export class AccountProfile implements OnInit {
    readonly ui=inject(Studio);
    profile:any=null;
    loading=true;
    error='';
    ngOnInit(){this.load();}
    async load(){
        this.loading=true;this.error='';
        try{this.profile=await this.ui.api('/account/profile');}
        catch(e:any){this.error=e.message;}
        finally{this.loading=false;}
    }
    save(){
        if(this.loading||!this.profile)return;
        this.loading=true;
        this.ui.run(async()=>{
            try{
                const {first_name,last_name,email}=this.profile;
                this.profile=await this.ui.api('/account/profile','PUT',{first_name,last_name,email});
                this.ui.toast('Profilo aggiornato');
            }finally{this.loading=false;}
        });
    }
}
