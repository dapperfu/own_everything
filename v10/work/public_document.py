"""Read one public HTTPS product document without cookies, proxies or private network access."""
import http.client
import ipaddress
import socket
import ssl
import time
from urllib.parse import urljoin, urlsplit

MAX_SIZE = 12 * 1024 * 1024


def public_addresses(host):
    addresses = list(dict.fromkeys(item[4][0] for item in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)))
    if not addresses:
        raise ValueError('The manufacturer hostname did not resolve.')
    for address in addresses:
        ip=ipaddress.ip_address(address)
        routed=getattr(ip,'ipv4_mapped',None) or ip
        if (not routed.is_global or routed.is_multicast or getattr(ip,'sixtofour',None) or getattr(ip,'teredo',None)
                or ip.version==6 and ip not in ipaddress.ip_network('2000::/3')):
            raise ValueError('Choose a public manufacturer HTTPS document.')
    return addresses


class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self,host,ip,timeout):
        super().__init__(host,443,timeout=timeout,context=ssl.create_default_context())
        self.ip=ip

    def connect(self):
        raw=socket.create_connection((self.ip,443),self.timeout)
        try:
            self.sock=self._context.wrap_socket(raw,server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def read(url):
    deadline=time.monotonic()+25
    for _ in range(5):
        target=urlsplit(url)
        if target.scheme!='https' or target.username is not None or target.password is not None or target.port not in (443,None) or not target.hostname:
            raise ValueError('A public HTTPS source on the standard port is required.')
        if any(ord(c)<32 or ord(c)==127 for c in url):
            raise ValueError('Invalid source URL.')
        host=target.hostname.encode('idna').decode('ascii')
        request=(target.path or '/')+('?' + target.query if target.query else '')
        for ip in public_addresses(host):
            remaining=deadline-time.monotonic()
            if remaining<=0:raise TimeoutError('Manufacturer request timed out.')
            conn=PinnedHTTPS(host,ip,min(6,remaining))
            try:
                conn.request('GET',request,headers={'Accept-Encoding':'identity','User-Agent':'CAD-Workshop/1.0 supplier-document review'})
                response=conn.getresponse()
                if response.status in (301,302,303,307,308):
                    location=response.getheader('Location')
                    if not location:raise ValueError('Manufacturer redirect has no destination.')
                    url=urljoin(url,location)
                    break
                if response.status!=200:
                    return response.status,url,b'',response.getheader('Content-Type','')
                if int(response.getheader('Content-Length') or 0)>MAX_SIZE:
                    raise ValueError('The document exceeds 12 MiB. Choose the specific part sheet.')
                chunks=bytearray()
                while len(chunks)<=MAX_SIZE:
                    if time.monotonic()>=deadline:raise TimeoutError('Manufacturer request timed out.')
                    chunk=response.read1(min(65536,MAX_SIZE+1-len(chunks)))
                    if not chunk:break
                    chunks.extend(chunk)
                if len(chunks)>MAX_SIZE:
                    raise ValueError('The document exceeds 12 MiB. Choose the specific part sheet.')
                return 200,url,bytes(chunks),response.getheader('Content-Type','')
            except (OSError,http.client.HTTPException) as exc:
                last=exc
            finally:
                conn.close()
        else:
            raise OSError('The public manufacturer host could not be reached.') from last
    raise ValueError('Too many manufacturer redirects.')
