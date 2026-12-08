import http from 'k6/http';
import {check,sleep} from 'k6';
export const options={vus:5,duration:'20s',thresholds:{http_req_failed:['rate<0.01'],checks:['rate>0.99']}};
export default function(){const response=http.post(`${__ENV.BASE_URL||'http://127.0.0.1:8000'}/v1/run`,JSON.stringify({mode:'retail',prompt:'Find a suitable mattress',budget:800}),{headers:{'Content-Type':'application/json','X-API-Key':__ENV.AGENTFORGE_API_KEY||''}});check(response,{'status 200':r=>r.status===200,'completed':r=>{try{return r.json('status')==='completed'}catch(e){return false}}});sleep(1);}
