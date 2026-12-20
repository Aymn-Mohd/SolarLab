from v3.rq3 import *
def test_perturb_applies_and_restores():
    base=pd.DataFrame(cell(5000,4,'small'))
    with perturb({}):same=pd.DataFrame(job((5000,'small','nominal',0,{})))
    np.testing.assert_allclose(same.net_kwh,base.net_kwh)
    with perturb({'residual':.05}):
        w=S.World(scenario(5000,'event',4));assert w.cfg['dust']['residual']==.05
    with perturb({'dust_rate':2}):
        assert S.World(scenario(5000,'event',4)).cfg['dust']['rate']==2*BASE['dust']['rate']
    assert S.World is World and C.plan is plan  # frozen modules untouched afterwards
    noisy=pd.DataFrame(job((5000,'small','est_bias',.019,{'est_bias':.019})))
    assert C.plan is plan and (noisy.upper_kwh==base.upper_kwh).all()  # clairvoyant optimum ignores estimator error
    assert not np.allclose(noisy.net_kwh,base.net_kwh)
    np.testing.assert_array_equal(noisy[noisy.policy=='oracle'].net_kwh,base[base.policy=='oracle'].net_kwh)
def test_cliff_matches_budget():
    hi,lo,b=cliff('default');c=b.w.cfg
    near=1+int(np.argmin(b.distance[1:]))
    for e,ok in [(hi-.5,True),(hi+.5,False)]:
        c2=copy.deepcopy(c);c2['service']['clean_wh']=e
        assert Budget(World(c2)).add(near,'clean')==ok
def test_srrc_signs():
    rng=np.random.default_rng(0);X=rng.random((300,3));y=3*X[:,0]-X[:,1]+.01*rng.normal(size=300)
    coef,r2=srrc(X,y);assert coef[0]>.8 and coef[1]<-.2 and abs(coef[2])<.1 and r2>.9
