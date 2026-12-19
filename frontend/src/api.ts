const API = (import.meta as any).env.VITE_API_URL || 'http://127.0.0.1:5000';
export async function api<T=any>(path:string, options:RequestInit={}, token?:string):Promise<T>{
 const headers:Record<string,string>={'Content-Type':'application/json',...(options.headers as Record<string,string>||{})};
 if(token) headers.Authorization=`Bearer ${token}`;
 const response=await fetch(`${API}${path}`,{...options,headers});
 if(!response.ok){let message=`Request failed (${response.status})`;try{message=(await response.json()).error||message}catch{};throw new Error(message)}
 return response.json();
}
export {API};
