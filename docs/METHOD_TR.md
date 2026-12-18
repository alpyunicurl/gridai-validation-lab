# Yöntem ve veri sözlüğü

## Durumlar ve işaretler

Zaman saniye, açı radyan, enerji MWh. 1 MVA baz, 1 MW anma, 1 MWh kapasite, 50 Hz. P ve Q pozitifken batarya ağa verir. `theta_source` ve `theta_controller` senkron referansa göre sarmalanmamış açılardır. `i_re,i_im` aynı eksende batarya akımıdır. `z1,z2` GFM’de filtreli P ve Q, GFL’de normalize faz hatası integrali ve filtreli bağıl hızdır. `source_f_hz` dış kaynağın iç hızıdır. `controller_f_hz` osilatör/PLL çıktısıdır. PCC açısı sarmalanmıştır. Olay sıçramasından türev almayın. Akım hedefi anlık PCC ekseninde, dinamik akım nominal döner eksende tutulur.

## Kayan enerji bütçesi

E MWh, S baz MVA, T saat, z SOC kesri, Pr MW. U=min(Pr,max(0,ηd E(z−zmin)/T))/S, L=−min(Pr,max(0,E(zmax−z)/(ηc T)))/S. Bu bir toplam AC güç zarfıdır. Yukarı marj, aynı anda akım ve Q uygunken U−P ile sınırlıdır. T sabit kaldığından her anda yeniden hesaplanan hedef, 900 saniyelik sabit güç taahhüdüyle aynı deney değildir.

## V4 komut düzeltmesinin türetilmesi

Her sabit Y kesiminde A=1/Zg+Y ve C=conj(Spv)/conj(V)². KCL türevinden A·Vdot+C·conj(Vdot)=b, b=jω0 x E/Zg+Idot elde edilir. Vdot=(conj(A)b−C·conj(b))/(|A|²−|C|²). Burada E iç kaynak fazörüdür. Pdot=Re(Vdot·conj(I)+V·conj(Idot)). Idot=(Icmd−I)/τ. U ve L için kırpılmış doğrusal fonksiyonun SOC doğrultusundaki tek taraflı türevleri kullanılır.

Önce V3 aktif öncelikli disk sınırlayıcısı uygulanır. Sonra q sabitken Pdot, hedef d akımının afin fonksiyonudur. Bu değeri [Ldot+(L−P)/τ, Udot+(U−P)/τ] aralığına getiren en yakın d hesaplanır. Doğrusal duyarlılık birim d artışıyla hesaplanır. Akım diski ve komut güç zarfı yeniden denetlenir. Pozitif duyarlılık, tekil olmayan dal ve uygulanabilir komut gereklidir. İhlalde çözüm açıkça durur. Çıktıda P hiçbir zaman kırpılmaz. `guard_change_pu` hedef akım değişiminin normu, `guard_residual_pu_s` türev eşitsizliğinin pozitif ihlalidir. `current_clip` ve `reserve_clip` ham istek üzerindeki koşullardır, birlikte görülebilir. Doyum süresi olarak örnek sayısı kullanılmaz.

Bu kuralla h=U−P ve h=P−L için hdot≥−h/τ olur. Başlangıç uygunsa ve varsayımlar kesintisiz sağlanıyorsa h(t)≥h(0)exp(−t/τ). Y sıçraması, değişen PV, ölçüm gecikmesi, model hatası, çözüm toleransı ve ayrık uygulama bu çıkarımın kapsamı dışındadır. Her durumda sıçramanın iki yanı ayrıca incelenmelidir.

## Sayısal ayrımlar

Radau Jacobian hesabı ilk dokuz sütuna merkezi fark uygular. Son iki sütun pasif enerji sayaçları nedeniyle tam sıfırdır. Kırpma köşelerindeki fark, klasik türev iddiası taşımaz. `solver_stats.csv` içindeki nfev, kullanıcı Jacobian fonksiyonunun iç çağrılarını kapsamaz. Özgün uyarı incelemesi sadece SciPy 1.17.0 iç yordamını izler. Tepe deneyinde her iki sürüme aynı merkezi fark Jacobian verilir. DOP853 Jacobian kullanmaz.

Bağımsız QS kodu kaynak açısını eler, frekansı Hz ve depolanmış enerjiyi MWh olarak taşır. Sabit baz 1 MWh olduğundan enerji ve SOC sayıları aynıdır. Dönen çerçeve nedeniyle akım denklemine −j2πΔf I eklenir. Sınırlama doğrudan P–Q düzlemindedir. Gerilim dikdörtgen Newton çözümüyle bulunur. RL varyantında dış hat akımı iki ek gerçek durumdur. Aktif denge R|Ig|² kaybına ek olarak (X/ω0)Re(conj(Ig)·Igdot) manyetik depolama terimini içerir.

## Kapsam ve eşikler

Test etiketleri, gerçek değer ve eşik her validation.csv içinde bulunur. Farklı büyüklüklere farklı mühendislik toleransları seçilmiştir. Bunlar bu küçük pilot için regresyon eşikleridir. Tam tur açı bayrağı, kararlılık sınırı veya koruma ayarı değildir. LSODA karşılaştırmasındaki 1e−5 mutlak üst sınır her alanın kendi birimindedir. Ayrıca her hata ayrı raporlanır. `audit/check.py` güç ve sınırları 1 MVA, 1 MWh ana matrisi için tekrar hesaplar.
