from django.core.management.base import BaseCommand, CommandError
from django.utils.text import slugify
from django.db import transaction
from django.db.models import Q
from recipes.models import Recipe, Category, Ingredient, RecipeIngredient, Step

def models_q_demo():
    return Q(slug__startswith="v8-demo-") | Q(summary__startswith="Biến thể công thức minh họa")

RECIPES = [{'title': 'Thịt kho trứng nước dừa',
  'category': 'Món kho',
  'minutes': 60,
  'budget': 95000,
  'summary': 'Thịt ba chỉ mềm béo, trứng thấm nước màu và nước dừa, ăn cùng cơm nóng.',
  'ingredients': [('thịt ba chỉ', 500, 'g'),
                  ('trứng vịt', 4, 'quả'),
                  ('nước dừa tươi', 400, 'ml'),
                  ('nước mắm', 3, 'muỗng canh'),
                  ('đường', 2, 'muỗng canh'),
                  ('hành tím', 2, 'củ'),
                  ('tỏi', 3, 'tép'),
                  ('tiêu', 0.5, 'muỗng cà phê')],
  'steps': ['Rửa thịt, chà nhẹ với muối, rửa lại và để ráo. Cắt miếng vuông khoảng 3–4 cm để khi kho không '
            'bị nát. Ướp thịt với nước mắm, đường, hành tím băm, tỏi băm và tiêu trong 20 phút.',
            'Luộc trứng 8–10 phút tính từ lúc nước sôi, ngâm nước mát rồi bóc vỏ. Nếu thích trứng có mặt '
            'ngoài dai nhẹ, có thể áp chảo nhanh với ít dầu.',
            'Cho một ít đường và nước vào nồi, đun lửa vừa đến khi chuyển màu cánh gián thì thêm chút nước '
            'nóng để tạo nước màu. Cho thịt vào đảo săn 4–5 phút.',
            'Đổ nước dừa vào xâm xấp mặt thịt, đun sôi rồi hớt bọt. Hạ lửa nhỏ, đậy hé nắp kho 35–45 phút. '
            'Cho trứng vào 15 phút cuối, nêm lại vừa ăn. Nước kho sánh nhẹ là đạt.']},
 {'title': 'Cá sốt cà chua',
  'category': 'Món chính',
  'minutes': 30,
  'budget': 65000,
  'summary': 'Cá chiên sơ rồi rim với cà chua, hành thì là; món mặn dễ ăn trong bữa cơm nhà.',
  'ingredients': [('cá rô phi hoặc cá basa', 500, 'g'),
                  ('cà chua', 3, 'quả'),
                  ('hành tím', 2, 'củ'),
                  ('hành lá', 2, 'nhánh'),
                  ('thì là', 1, 'ít'),
                  ('nước mắm', 2, 'muỗng canh'),
                  ('đường', 1, 'muỗng cà phê'),
                  ('dầu ăn', 2, 'muỗng canh')],
  'steps': ['Làm sạch cá, thấm thật khô, cắt khúc vừa ăn. Ướp với 1 muỗng canh nước mắm và chút tiêu trong '
            '10 phút.',
            'Rửa cà chua, bổ múi cau. Hành tím băm nhỏ; hành lá và thì là rửa sạch, cắt khúc.',
            'Làm nóng dầu, áp chảo cá mỗi mặt 2–3 phút cho săn vàng, gắp ra. Dùng chảo đó phi thơm hành tím, '
            'cho cà chua vào đảo đến khi mềm và ra sốt.',
            'Thêm khoảng 100 ml nước, phần nước mắm còn lại và đường. Cho cá vào rim lửa nhỏ 8–10 phút, trở '
            'nhẹ một lần để cá thấm. Rắc hành lá, thì là rồi tắt bếp.']},
 {'title': 'Gà rang gừng',
  'category': 'Món chính',
  'minutes': 35,
  'budget': 85000,
  'summary': 'Thịt gà săn thơm, áo lớp nước mắm gừng đậm đà, hợp ăn cùng cơm trắng.',
  'ingredients': [('thịt gà', 600, 'g'),
                  ('gừng', 1, 'nhánh'),
                  ('hành tím', 2, 'củ'),
                  ('nước mắm', 2, 'muỗng canh'),
                  ('đường', 1, 'muỗng cà phê'),
                  ('tiêu', 0.5, 'muỗng cà phê'),
                  ('dầu ăn', 1, 'muỗng canh')],
  'steps': ['Chà gà với muối và vài lát gừng, rửa sạch, để ráo rồi chặt miếng vừa ăn. Gừng thái sợi, hành '
            'tím băm nhỏ.',
            'Ướp gà với nước mắm, đường, tiêu và một nửa gừng trong 15 phút.',
            'Làm nóng dầu, phi hành tím thơm. Cho gà vào rang lửa vừa, đảo đến khi thịt săn và da hơi vàng.',
            'Thêm 80–100 ml nước nóng, phần gừng còn lại. Đậy nắp om 12–15 phút đến khi gà chín; mở nắp, '
            'tăng lửa đảo cho nước sốt bám quanh miếng gà. Nếm lại trước khi tắt bếp.']},
 {'title': 'Đậu phụ sốt cà chua',
  'category': 'Món chay',
  'minutes': 20,
  'budget': 35000,
  'summary': 'Đậu phụ mềm béo quyện sốt cà chua chua ngọt, món chay giản dị và tiết kiệm.',
  'ingredients': [('đậu phụ', 3, 'bìa'),
                  ('cà chua', 3, 'quả'),
                  ('hành khô', 1, 'củ'),
                  ('hành lá', 2, 'nhánh'),
                  ('nước mắm chay', 1, 'muỗng canh'),
                  ('đường', 1, 'muỗng cà phê'),
                  ('dầu ăn', 2, 'muỗng canh')],
  'steps': ['Đậu phụ để ráo, cắt miếng vuông. Có thể áp chảo với ít dầu đến khi hai mặt vàng nhẹ; nếu muốn '
            'món mềm, giữ đậu trắng và không chiên.',
            'Cà chua rửa sạch, thái hạt lựu. Hành khô băm nhỏ, hành lá thái nhỏ.',
            'Phi thơm hành, cho cà chua vào đảo 3–4 phút. Thêm 80 ml nước, đường và nước mắm chay, đun đến '
            'khi cà chua nhừ thành sốt.',
            'Cho đậu phụ vào chảo, lắc nhẹ để sốt phủ đều. Om lửa nhỏ 5–7 phút, nếm lại rồi rắc hành lá.']},
 {'title': 'Canh rau ngót thịt băm',
  'category': 'Món canh',
  'minutes': 20,
  'budget': 40000,
  'summary': 'Bát canh thanh mát với rau ngót mềm và thịt băm ngọt nước.',
  'ingredients': [('rau ngót', 1, 'bó'),
                  ('thịt heo băm', 150, 'g'),
                  ('hành tím', 1, 'củ'),
                  ('nước', 900, 'ml'),
                  ('nước mắm', 1, 'muỗng canh'),
                  ('muối', 0.5, 'muỗng cà phê')],
  'steps': ['Tuốt lấy lá rau ngót, bỏ lá già và cọng cứng. Rửa nhiều lần, vò nhẹ cho lá hơi dập để nhanh '
            'mềm.',
            'Ướp thịt băm với chút nước mắm và hành tím băm trong 5–10 phút.',
            'Đun nóng nồi với chút dầu, phi thơm hành tím rồi cho thịt vào đảo tơi đến khi săn.',
            'Thêm nước, đun sôi và hớt bọt. Cho rau ngót vào, nấu 3–5 phút đến khi rau mềm. Nêm muối, nước '
            'mắm vừa ăn rồi tắt bếp.']},
 {'title': 'Canh bí đỏ nấu tôm',
  'category': 'Món canh',
  'minutes': 25,
  'budget': 50000,
  'summary': 'Bí đỏ bùi ngọt nấu cùng tôm tươi, nước canh trong và dễ ăn.',
  'ingredients': [('bí đỏ', 400, 'g'),
                  ('tôm tươi', 150, 'g'),
                  ('hành tím', 1, 'củ'),
                  ('nước', 800, 'ml'),
                  ('nước mắm', 1, 'muỗng canh'),
                  ('hành lá', 2, 'nhánh')],
  'steps': ['Bí đỏ gọt vỏ, bỏ ruột, rửa sạch rồi cắt miếng dày khoảng 2 cm. Tôm bóc vỏ, bỏ chỉ lưng, băm '
            'hoặc để nguyên tùy thích.',
            'Ướp tôm với chút nước mắm và tiêu trong 5 phút. Hành tím băm nhỏ, hành lá thái nhỏ.',
            'Phi thơm hành tím, cho tôm vào xào nhanh đến khi đổi màu. Đổ nước vào nồi và đun sôi.',
            'Cho bí đỏ vào nấu 8–12 phút tùy độ dày đến khi vừa mềm. Nêm lại, rắc hành lá và tắt bếp.']},
 {'title': 'Rau muống xào tỏi',
  'category': 'Món xào',
  'minutes': 12,
  'budget': 18000,
  'summary': 'Rau muống xanh giòn, thơm mùi tỏi, món rau quen thuộc cho bữa cơm.',
  'ingredients': [('rau muống', 1, 'bó'),
                  ('tỏi', 4, 'tép'),
                  ('dầu ăn', 1.5, 'muỗng canh'),
                  ('nước mắm', 1, 'muỗng cà phê'),
                  ('muối', 0.5, 'muỗng cà phê')],
  'steps': ['Nhặt bỏ lá úa và phần gốc già, rửa sạch. Cắt khúc khoảng 7–8 cm, để ráo. Tỏi bóc vỏ, đập dập và '
            'băm nhỏ.',
            'Đun nồi nước sôi với chút muối, chần rau 30–45 giây rồi vớt ra để ráo. Bước này giúp rau nhanh '
            'chín và giữ màu.',
            'Làm nóng chảo thật nóng, cho dầu và tỏi vào phi thơm. Cho rau vào đảo nhanh trên lửa lớn.',
            'Nêm muối và nước mắm, đảo thêm 1–2 phút đến khi rau vừa chín giòn. Không xào quá lâu để rau '
            'không ra nhiều nước.']},
 {'title': 'Trứng chiên thịt băm',
  'category': 'Món chính',
  'minutes': 15,
  'budget': 30000,
  'summary': 'Trứng mềm xốp, có thịt băm và hành lá, làm nhanh cho bữa cơm bận rộn.',
  'ingredients': [('trứng gà', 4, 'quả'),
                  ('thịt heo băm', 100, 'g'),
                  ('hành lá', 2, 'nhánh'),
                  ('hành tím', 1, 'củ'),
                  ('nước mắm', 1, 'muỗng cà phê'),
                  ('dầu ăn', 1.5, 'muỗng canh')],
  'steps': ['Hành tím băm nhỏ, hành lá thái mỏng. Đập trứng vào tô, thêm nước mắm và đánh tan vừa phải.',
            'Phi thơm hành tím với một ít dầu, cho thịt băm vào đảo tơi đến khi thịt chín và ráo nước. Để '
            'nguội bớt.',
            'Trộn thịt với trứng và hành lá. Làm nóng chảo chống dính, thêm dầu rồi đổ hỗn hợp trứng vào.',
            'Chiên lửa nhỏ vừa, đậy nắp 2–3 phút cho mặt trên se lại. Lật trứng hoặc gập đôi, chiên thêm đến '
            'khi trứng chín hoàn toàn.']},
 {'title': 'Thịt ba chỉ rang cháy cạnh',
  'category': 'Món chính',
  'minutes': 25,
  'budget': 75000,
  'summary': 'Thịt ba chỉ rang xém cạnh, thấm nước mắm và hành, ăn cùng cơm nóng.',
  'ingredients': [('thịt ba chỉ', 500, 'g'),
                  ('hành tím', 2, 'củ'),
                  ('nước mắm', 1.5, 'muỗng canh'),
                  ('đường', 1, 'muỗng cà phê'),
                  ('tiêu', 0.5, 'muỗng cà phê'),
                  ('hành lá', 2, 'nhánh')],
  'steps': ['Thịt rửa sạch, thấm khô và thái lát mỏng khoảng 0,5 cm. Hành tím băm nhỏ, hành lá thái khúc.',
            'Cho thịt vào chảo nguội, rang lửa vừa để mỡ từ từ tiết ra. Đảo đều đến khi cạnh thịt xém vàng '
            'và phần mỡ bớt ngấy.',
            'Chắt bớt mỡ nếu quá nhiều, cho hành tím vào đảo thơm. Thêm nước mắm, đường và tiêu.',
            'Đảo nhanh 1–2 phút cho gia vị áo đều miếng thịt. Rắc hành lá, tắt bếp và dùng nóng.']},
 {'title': 'Sườn rim mặn ngọt',
  'category': 'Món chính',
  'minutes': 40,
  'budget': 90000,
  'summary': 'Sườn non rim mềm với nước mắm, đường và chút chua dịu, rất đưa cơm.',
  'ingredients': [('sườn non', 500, 'g'),
                  ('tỏi', 3, 'tép'),
                  ('nước mắm', 2, 'muỗng canh'),
                  ('đường', 1.5, 'muỗng canh'),
                  ('giấm hoặc chanh', 1, 'muỗng cà phê'),
                  ('nước', 150, 'ml')],
  'steps': ['Sườn chặt miếng vừa ăn, rửa sạch. Chần sườn trong nước sôi 2 phút, đổ bỏ nước và rửa lại để '
            'loại bọt bẩn.',
            'Ướp sườn với 1 muỗng nước mắm, tiêu và tỏi băm trong 10 phút.',
            'Áp chảo sườn với ít dầu đến khi các mặt hơi vàng. Thêm nước, đậy nắp om lửa nhỏ 15–20 phút cho '
            'sườn mềm.',
            'Pha phần nước mắm còn lại với đường và giấm, đổ vào chảo. Rim không đậy nắp, đảo đến khi nước '
            'sốt sánh và bám quanh sườn.']},
 {'title': 'Tôm rang thịt ba chỉ',
  'category': 'Món chính',
  'minutes': 25,
  'budget': 85000,
  'summary': 'Tôm ngọt chắc rang cùng thịt ba chỉ, nêm mắm đường vừa vị miền nhà.',
  'ingredients': [('tôm tươi', 250, 'g'),
                  ('thịt ba chỉ', 200, 'g'),
                  ('hành tím', 2, 'củ'),
                  ('nước mắm', 1.5, 'muỗng canh'),
                  ('đường', 1, 'muỗng cà phê'),
                  ('hành lá', 2, 'nhánh')],
  'steps': ['Tôm cắt râu, rút chỉ lưng, rửa sạch và để ráo. Thịt ba chỉ thái lát mỏng. Hành tím băm nhỏ.',
            'Ướp thịt với chút nước mắm và tiêu. Tôm ướp riêng với một ít muối trong 5 phút.',
            'Cho thịt vào chảo rang đến khi ra mỡ và xém cạnh. Gắp bớt mỡ nếu nhiều, thêm hành tím phi thơm.',
            'Cho tôm vào rang đến khi chuyển màu đỏ cam. Nêm nước mắm, đường, đảo lửa vừa đến khi nước cạn '
            'sánh. Rắc hành lá.']},
 {'title': 'Bò xào bông cải xanh',
  'category': 'Món xào',
  'minutes': 20,
  'budget': 85000,
  'summary': 'Thịt bò mềm xào nhanh với bông cải xanh giòn, thích hợp bữa cơm đủ rau.',
  'ingredients': [('thịt bò', 250, 'g'),
                  ('bông cải xanh', 300, 'g'),
                  ('tỏi', 3, 'tép'),
                  ('dầu hào', 1, 'muỗng canh'),
                  ('nước tương', 1, 'muỗng cà phê'),
                  ('dầu ăn', 1.5, 'muỗng canh')],
  'steps': ['Thịt bò thái lát mỏng ngang thớ. Ướp với dầu hào, nước tương và chút tiêu trong 10 phút.',
            'Bông cải tách miếng vừa ăn, ngâm nước muối loãng rồi rửa sạch. Chần trong nước sôi 1 phút, vớt '
            'ra để ráo.',
            'Làm nóng chảo với dầu, phi thơm tỏi. Cho bò vào xào lửa lớn khoảng 1 phút đến khi vừa đổi màu, '
            'trút ra đĩa.',
            'Thêm chút dầu nếu cần, cho bông cải vào đảo 2 phút. Cho bò trở lại chảo, đảo nhanh thêm 30–60 '
            'giây, nêm lại rồi tắt bếp.']},
 {'title': 'Canh chua cá lóc',
  'category': 'Món canh',
  'minutes': 35,
  'budget': 80000,
  'summary': 'Canh chua miền Nam với cá lóc, cà chua, dứa và rau thơm, vị chua ngọt hài hòa.',
  'ingredients': [('cá lóc', 500, 'g'),
                  ('dứa', 150, 'g'),
                  ('cà chua', 2, 'quả'),
                  ('đậu bắp', 100, 'g'),
                  ('giá đỗ', 100, 'g'),
                  ('me vắt', 30, 'g'),
                  ('rau om, ngò gai', 1, 'ít'),
                  ('nước', 1.2, 'lít')],
  'steps': ['Cá lóc làm sạch, cắt khúc, rửa với muối và gừng rồi để ráo. Dứa thái lát, cà chua bổ múi cau, '
            'đậu bắp cắt xéo.',
            'Dầm me với nước nóng, lọc lấy nước cốt. Rau om và ngò gai rửa sạch, thái nhỏ.',
            'Đun sôi nước, cho nước me và dứa vào nấu 3 phút để tạo vị chua ngọt. Thêm cà chua.',
            'Cho cá vào nấu lửa vừa 7–10 phút, không khuấy mạnh để cá không nát. Thêm đậu bắp và giá, nấu '
            'thêm 2–3 phút. Nêm muối, nước mắm, đường vừa vị rồi rắc rau thơm.']},
 {'title': 'Đậu phụ nhồi thịt sốt cà',
  'category': 'Món chính',
  'minutes': 35,
  'budget': 55000,
  'summary': 'Đậu phụ nhồi thịt băm, áp chảo vàng rồi om trong sốt cà chua đậm đà.',
  'ingredients': [('đậu phụ', 3, 'bìa'),
                  ('thịt heo băm', 150, 'g'),
                  ('cà chua', 3, 'quả'),
                  ('hành lá', 2, 'nhánh'),
                  ('hành tím', 1, 'củ'),
                  ('nước mắm', 1, 'muỗng canh')],
  'steps': ['Đậu phụ cắt miếng dày, dùng thìa nhỏ khoét nhẹ phần giữa. Phần đậu khoét ra nghiền nhỏ.',
            'Trộn thịt băm với phần đậu nghiền, hành lá, hành tím băm, chút nước mắm và tiêu. Nhồi hỗn hợp '
            'vào giữa miếng đậu.',
            'Áp chảo phần đậu có nhân trước, sau đó trở nhẹ các mặt đến khi vàng. Gắp ra đĩa.',
            'Phi thơm hành, cho cà chua thái nhỏ vào nấu mềm. Thêm khoảng 100 ml nước, nêm nước mắm và chút '
            'đường. Xếp đậu vào om 8–10 phút, múc sốt phủ lên mặt nhân đến khi thịt chín.']},
 {'title': 'Cánh gà chiên nước mắm',
  'category': 'Món chính',
  'minutes': 35,
  'budget': 75000,
  'summary': 'Cánh gà chiên vàng giòn, áo sốt nước mắm tỏi thơm ngọt mặn.',
  'ingredients': [('cánh gà', 600, 'g'),
                  ('tỏi', 4, 'tép'),
                  ('nước mắm', 2, 'muỗng canh'),
                  ('đường', 1.5, 'muỗng canh'),
                  ('bột bắp', 2, 'muỗng canh'),
                  ('dầu ăn', 400, 'ml')],
  'steps': ['Cánh gà rửa sạch, chặt đôi ở khớp, thấm thật khô. Ướp chút muối và tiêu trong 10 phút.',
            'Áo một lớp bột bắp thật mỏng quanh cánh gà. Đun dầu nóng vừa, chiên gà từng mẻ 8–10 phút đến '
            'khi vàng và chín bên trong. Vớt ra để ráo.',
            'Băm tỏi. Pha nước mắm với đường và 2 muỗng canh nước lọc.',
            'Chắt bớt dầu, giữ lại khoảng 1 muỗng canh. Phi thơm tỏi, đổ hỗn hợp nước mắm vào đun sôi nhẹ. '
            'Cho gà vào đảo nhanh đến khi sốt keo bám đều.']},
 {'title': 'Bún chả Hà Nội',
  'category': 'Món nước',
  'minutes': 60,
  'budget': 120000,
  'summary': 'Thịt ba chỉ và chả viên nướng thơm, ăn với bún tươi, rau sống và nước chấm chua ngọt.',
  'ingredients': [('thịt ba chỉ', 350, 'g'),
                  ('thịt nạc vai xay', 250, 'g'),
                  ('bún tươi', 800, 'g'),
                  ('nước mắm', 5, 'muỗng canh'),
                  ('đu đủ xanh', 150, 'g'),
                  ('cà rốt', 1, 'củ'),
                  ('tỏi', 3, 'tép'),
                  ('rau sống', 1, 'đĩa')],
  'steps': ['Thịt ba chỉ thái lát mỏng. Thịt xay trộn với hành tím băm, chút nước mắm, đường, tiêu và dầu '
            'ăn; viên thành miếng dẹt. Ướp cả hai loại thịt ít nhất 30 phút.',
            'Đu đủ và cà rốt gọt vỏ, thái lát mỏng. Bóp nhẹ với chút muối, rửa lại rồi ngâm trong hỗn hợp '
            'giấm và đường khoảng 15 phút.',
            'Nướng thịt trên vỉ hoặc nồi chiên không dầu ở 180–200°C, trở mặt giữa chừng đến khi thịt chín '
            'và xém cạnh. Thời gian tùy thiết bị, thường 10–15 phút mỗi mẻ.',
            'Pha nước chấm gồm nước mắm, đường, nước ấm, nước cốt chanh hoặc giấm và tỏi ớt băm. Cho đồ chua '
            'vào. Dọn thịt nướng với bún, rau sống và nước chấm.']},
 {'title': 'Phở gà Hà Nội',
  'category': 'Món nước',
  'minutes': 90,
  'budget': 130000,
  'summary': 'Nước dùng gà trong thơm mùi gừng, hành nướng và gia vị phở; ăn cùng bánh phở và rau thơm.',
  'ingredients': [('gà ta', 1, 'con khoảng 1,2 kg'),
                  ('bánh phở', 800, 'g'),
                  ('gừng', 1, 'nhánh'),
                  ('hành tây', 1, 'củ'),
                  ('hành tím', 3, 'củ'),
                  ('quế', 1, 'thanh nhỏ'),
                  ('hoa hồi', 2, 'cánh'),
                  ('nước mắm', 2, 'muỗng canh')],
  'steps': ['Gà làm sạch, xát muối và gừng rồi rửa lại. Nướng sơ gừng, hành tây và hành tím trên bếp hoặc '
            'chảo khô đến khi thơm.',
            'Cho gà vào nồi nước lạnh, đun sôi nhẹ và hớt bọt. Thêm hành gừng nướng, quế và hoa hồi đã rang '
            'thơm. Hạ lửa để nước chỉ sôi lăn tăn.',
            'Luộc gà khoảng 25–35 phút tùy kích thước đến khi chín, vớt ra ngâm nguội nhanh để da săn. Tiếp '
            'tục ninh xương và nước dùng thêm 30–40 phút, nêm nước mắm và muối.',
            'Chần bánh phở, xếp thịt gà xé hoặc thái lát lên trên. Chan nước dùng thật nóng, thêm hành lá, '
            'rau mùi, lá chanh thái chỉ và tiêu.']},
 {'title': 'Cơm chiên trứng rau củ',
  'category': 'Món chính',
  'minutes': 15,
  'budget': 30000,
  'summary': 'Cơm nguội rang tơi với trứng, cà rốt và đậu Hà Lan; nhanh gọn cho bữa sáng hoặc bữa tối.',
  'ingredients': [('cơm nguội', 3, 'bát'),
                  ('trứng gà', 2, 'quả'),
                  ('cà rốt', 0.5, 'củ'),
                  ('đậu Hà Lan', 50, 'g'),
                  ('hành lá', 2, 'nhánh'),
                  ('nước tương', 1, 'muỗng canh'),
                  ('dầu ăn', 1.5, 'muỗng canh')],
  'steps': ['Dùng cơm nguội để hạt cơm khô và tơi. Nếu cơm vón cục, dùng tay sạch bóp tơi trước khi rang.',
            'Cà rốt thái hạt lựu nhỏ. Đậu Hà Lan rã đông nếu dùng loại đông lạnh. Hành lá thái nhỏ, trứng '
            'đánh tan.',
            'Làm nóng chảo, cho dầu và trứng vào đảo nhanh cho trứng vừa đông thành miếng nhỏ, gắp ra.',
            'Thêm chút dầu, xào cà rốt và đậu Hà Lan 2–3 phút. Cho cơm vào đảo trên lửa lớn, nêm nước tương. '
            'Trộn trứng trở lại, thêm hành lá và rang đến khi cơm nóng đều.']},
 {'title': 'Khoai tây xào thịt bò',
  'category': 'Món xào',
  'minutes': 25,
  'budget': 75000,
  'summary': 'Khoai tây mềm bùi, thịt bò xào nhanh với hành tây, món mặn dễ ăn.',
  'ingredients': [('thịt bò', 200, 'g'),
                  ('khoai tây', 2, 'củ'),
                  ('hành tây', 0.5, 'củ'),
                  ('tỏi', 2, 'tép'),
                  ('dầu hào', 1, 'muỗng canh'),
                  ('dầu ăn', 1.5, 'muỗng canh')],
  'steps': ['Thịt bò thái lát ngang thớ, ướp dầu hào và chút tiêu 10 phút. Khoai tây gọt vỏ, thái lát mỏng, '
            'ngâm nước để không thâm.',
            'Luộc hoặc áp chảo khoai tây 4–5 phút cho gần chín, vớt ra để ráo. Hành tây thái múi cau, tỏi '
            'băm.',
            'Làm nóng chảo, phi thơm tỏi rồi xào bò lửa lớn khoảng 1 phút, trút ra đĩa để thịt không dai.',
            'Cho khoai tây vào xào đến khi mềm và hơi vàng, thêm hành tây. Cho bò trở lại, đảo nhanh, nêm '
            'lại và tắt bếp.']},
 {'title': 'Canh bí xanh nấu thịt băm',
  'category': 'Món canh',
  'minutes': 20,
  'budget': 35000,
  'summary': 'Bí xanh thanh mát nấu thịt băm, nước canh nhẹ và ngọt tự nhiên.',
  'ingredients': [('bí xanh', 400, 'g'),
                  ('thịt heo băm', 120, 'g'),
                  ('hành tím', 1, 'củ'),
                  ('nước', 900, 'ml'),
                  ('hành lá', 2, 'nhánh'),
                  ('nước mắm', 1, 'muỗng canh')],
  'steps': ['Bí xanh gọt vỏ, bỏ ruột mềm nếu có, rửa sạch và thái lát vừa ăn. Hành tím băm nhỏ, hành lá thái '
            'nhỏ.',
            'Ướp thịt băm với chút nước mắm và tiêu trong 5 phút.',
            'Phi thơm hành tím, cho thịt vào đảo tơi đến khi săn. Thêm nước và đun sôi, hớt bọt.',
            'Cho bí xanh vào nấu 5–7 phút đến khi bí trong và vừa mềm. Nêm lại, rắc hành lá rồi tắt bếp.']},
 {'title': 'Đậu phụ chiên sả',
  'category': 'Món chay',
  'minutes': 20,
  'budget': 30000,
  'summary': 'Đậu phụ chiên vàng giòn cạnh, áo sả băm thơm, ăn kèm nước tương.',
  'ingredients': [('đậu phụ', 3, 'bìa'),
                  ('sả', 3, 'củ'),
                  ('tỏi', 2, 'tép'),
                  ('nước tương', 1, 'muỗng canh'),
                  ('đường', 0.5, 'muỗng cà phê'),
                  ('dầu ăn', 3, 'muỗng canh')],
  'steps': ['Đậu phụ để ráo, cắt miếng chữ nhật vừa ăn. Sả bỏ lớp già, rửa sạch và băm nhỏ; tỏi băm nhỏ.',
            'Làm nóng chảo với dầu, chiên đậu ở lửa vừa đến khi các mặt vàng giòn. Gắp ra giấy thấm dầu.',
            'Giữ lại một ít dầu trong chảo, cho sả và tỏi vào phi lửa nhỏ đến khi thơm, không để cháy.',
            'Thêm nước tương, đường và 1–2 muỗng nước lọc. Cho đậu vào đảo nhẹ để gia vị bám đều. Tắt bếp và '
            'dùng nóng.']},
 {'title': 'Cà chua trứng',
  'category': 'Món chính',
  'minutes': 15,
  'budget': 25000,
  'summary': 'Món xào mềm nhẹ từ cà chua và trứng, nấu nhanh với nguyên liệu dễ tìm.',
  'ingredients': [('cà chua', 3, 'quả'),
                  ('trứng gà', 3, 'quả'),
                  ('hành lá', 2, 'nhánh'),
                  ('nước mắm', 1, 'muỗng cà phê'),
                  ('dầu ăn', 1, 'muỗng canh'),
                  ('đường', 0.5, 'muỗng cà phê')],
  'steps': ['Cà chua rửa sạch, bổ múi cau. Hành lá thái nhỏ. Trứng đập ra bát, đánh tan cùng chút nước mắm.',
            'Làm nóng chảo với dầu, đổ trứng vào đảo nhẹ đến khi trứng vừa đông khoảng 70%, gắp ra đĩa.',
            'Cho cà chua vào chảo, đảo 2–3 phút đến khi mềm. Thêm chút nước nếu chảo khô, nêm đường và muối '
            'vừa ăn.',
            'Cho trứng trở lại chảo, đảo nhẹ để trứng quyện với cà chua. Rắc hành lá, tắt bếp khi trứng vừa '
            'chín mềm.']}]

PHOTO_DATA = {
    "Phở gà Hà Nội": (
        "https://commons.wikimedia.org/wiki/Special:FilePath/Chicken_pho.jpg",
        "Ảnh: balise42 (Isabelle Hurbain-Palatin), Wikimedia Commons, CC BY-SA 2.0 — https://creativecommons.org/licenses/by-sa/2.0/"
    ),
    "Bún chả Hà Nội": (
        "https://commons.wikimedia.org/wiki/Special:FilePath/Bun_cha_Hanoi.jpg",
        "Ảnh: Weetjesman, Wikimedia Commons, CC BY-SA 4.0 — https://creativecommons.org/licenses/by-sa/4.0/"
    ),
}

class Command(BaseCommand):
    help = "Ẩn dữ liệu demo v8-demo và bổ sung bộ công thức món ăn gia đình HOAN KITCHEN."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Xác nhận thực hiện thay đổi dữ liệu.")

    @transaction.atomic
    def handle(self, *args, **options):
        demo_qs = Recipe.objects.filter(models_q_demo(), published=True)
        existing_titles = {title.lower() for title in Recipe.objects.values_list("title", flat=True)}
        to_add = [item for item in RECIPES if item["title"].lower() not in existing_titles]
        if not options["apply"]:
            self.stdout.write(
                f"Xem trước: sẽ ẩn {demo_qs.count()} công thức demo, thêm {len(to_add)} món gia đình; "
                f"bỏ qua {len(RECIPES) - len(to_add)} món đã có. Chưa có dữ liệu nào bị thay đổi. "
                f"Sao lưu MySQL rồi chạy lại với --apply để xác nhận."
            )
            return
        hidden = demo_qs.update(published=False)
        created = 0
        skipped = 0
        for data in RECIPES:
            title = data["title"]
            existing = Recipe.objects.filter(title__iexact=title).first()
            if existing:
                if title in PHOTO_DATA and not existing.image and not existing.image_file:
                    existing.image, existing.media_credit = PHOTO_DATA[title]
                    existing.save(update_fields=["image", "media_credit"])
                skipped += 1
                continue
            category, _ = Category.objects.get_or_create(
                name=data["category"],
                defaults={"slug": slugify(data["category"]) or "mon-an"}
            )
            base_slug = slugify(title)[:185] or "mon-an"
            slug = base_slug
            suffix = 2
            while Recipe.objects.filter(slug=slug).exists():
                slug = f"{base_slug}-{suffix}"
                suffix += 1
            photo_url, credit = PHOTO_DATA.get(title, ("", ""))
            recipe = Recipe.objects.create(
                title=title, slug=slug,
                summary=data["summary"],
                category=category,
                region="Toàn quốc", season="all", diet="normal",
                difficulty="easy", minutes=data["minutes"],
                budget=data["budget"], servings=4,
                published=True, image=photo_url, media_credit=credit,
            )
            for name, amount, unit in data["ingredients"]:
                ingredient, _ = Ingredient.objects.get_or_create(name=name)
                RecipeIngredient.objects.create(
                    recipe=recipe, ingredient=ingredient, amount=amount, unit=unit
                )
            for number, instruction in enumerate(data["steps"], start=1):
                Step.objects.create(recipe=recipe, number=number, instruction=instruction)
            created += 1
        self.stdout.write(self.style.SUCCESS(
            f"Hoàn tất: đã ẩn {hidden} công thức demo; thêm {created} món gia đình; bỏ qua {skipped} món đã tồn tại. Không xóa bản ghi cũ."
        ))
