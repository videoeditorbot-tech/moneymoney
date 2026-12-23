# مكتبة الرسومات (بتعملها مرة واحدة)

ابدأ كل prompt بنفس الوصف ده، وارفق صورتك كمرجع للستايل:

    STYLE = 2D cartoon, bold clean outlines, soft cel shading, warm bright colors, same style as the reference image, no text

## الشخصيات: assets/characters/ (الاسم_الوضع.png)
الشخصيات: omar (شاب بجاكيت بني وشنطة زرقا) ، baba (بائع بمريلة سودا) ، mona (ست محجبة ببلوزة بنفسجي) ، mudir (راجل ببدلة)
الأوضاع: idle , talk , happy , surprised , confused

    STYLE. Full body of [وصف الشخصية], [الوضع], facing the viewer, centered with margins, plain solid pure green #00FF00 background, no shadow

- اعمل idle الأول، وبعدين اطلب من نفس المحادثة باقي الأوضاع عشان الشكل يثبت.
- talk = نفس idle بالظبط بس البق مفتوح (دي اللي بتعمل حركة الشفايف).
- ممنوع أي لبس أخضر.

## الخلفيات: assets/backgrounds/ (أفقي 16:9)
street , market , shop , home , bedroom , office , bank , school , cafe , factory , farm , oldtown

    STYLE. Wide 16:9 background of [المكان], empty foreground, no main characters

## الأشياء: assets/props/
money , coins , wallet , piggybank , phone , chart , house , car , eggs , wheat , bread , gold , bank_card , clock , book , bulb , question , cross , check

    STYLE. A single [الشيء], centered, plain solid pure green #00FF00 background

لو الشيء نفسه لونه أخضر ارفعه PNG بخلفية شفافة.

أقل حاجة عشان تجرب: شخصية واحدة (idle + talk) وخلفية واحدة.

## الحيوانات: assets/animals/
بتقف على الأرض جنب الشخصيات. نفس برومبت الأشياء (خلفية خضرا).
