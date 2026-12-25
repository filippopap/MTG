"use strict";
(async()=>{try{const s=await api("/session");if(s.authenticated){$("#nav").hidden=false;await showDecks()}else login()}catch(e){login();toast(e.message,true)}})();
