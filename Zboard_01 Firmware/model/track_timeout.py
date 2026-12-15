"""Kill and replace only the worker handling a slow track, including on Windows."""
import multiprocessing as mp
import time


def _serve(conn, factory, args):
    try:
        work=factory(*args)
        conn.send(('ready',None))
        while True:
            try:
                item=conn.recv()
            except EOFError:
                return
            if item is None:
                return
            try:
                value=work(item)
            except Exception as e:
                conn.send(('error',f'{type(e).__name__}: {str(e)[:250]}'))
            else:
                conn.send(('ok',value))
    finally:
        conn.close()


class DeadlineWorker:
    def __init__(self,factory,*args):
        self.factory,self.args=factory,args
        self.process=None

    def start(self,timeout=120):
        ctx=mp.get_context('spawn')
        self.conn,child=ctx.Pipe()
        self.process=ctx.Process(target=_serve,args=(child,self.factory,self.args),daemon=True)
        self.process.start()
        child.close()
        if self.receive(timeout)[0]!='ready':
            raise RuntimeError('Worker initialization failed')

    def receive(self,seconds):
        if not self.conn.poll(max(0,seconds)):
            self.close(force=True)
            raise TimeoutError('Wall-clock limit exceeded')
        try:
            status,value=self.conn.recv()
        except (EOFError,OSError) as error:
            self.close(force=True)
            raise RuntimeError('Worker exited') from error
        if status=='error':
            raise RuntimeError(value)
        return status,value

    def call(self,item,timeout):
        if self.process is None:
            self.start()
        deadline=time.monotonic()+timeout
        self.conn.send(item)
        return self.receive(deadline-time.monotonic())[1]

    def close(self,force=False):
        if self.process is None:
            return
        if not force:
            try:
                self.conn.send(None)
            except (OSError,EOFError):
                pass
            self.process.join(2)
        if self.process.is_alive():
            self.process.kill()
            self.process.join(5)
        self.conn.close()
        self.process.close()
        self.process=None
