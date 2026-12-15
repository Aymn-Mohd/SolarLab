from v87.sensor_run import main as run, cli, digest, write

def main(a):
    return run(a,drive=False)

if __name__=='__main__':
    cli(drive=False)
