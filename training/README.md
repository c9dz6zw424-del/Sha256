# تدريب Chatterbox لستوديو٣٦٢٢

[الأوزان الناتجة ومقاييس التجربتين على بيانات عامة](results/)

يدرب `finetune_t3.py` طبقة توقع رموز الصوت في Chatterbox T3 على الصوت والنص المتطابق. تبقى بقية الأوزان ثابتة. يقارن خسارة رموز الصوت قبل التدريب وبعد كل دورة على مقاطع تحقق مستقلة. يحفظ أوزان الطبقة المدربة إذا تحسنت خسارة التحقق. يلزم سماع نتائج من نصوص جديدة لقياس اللهجة والنطق.

## البيانات المحلية

حط ملف JSONL وملفات WAV في مجلد خاص. لكل سطر المفاتيح `audio` و`text` و`task` و`split`. استخدم `narration` لمقاطع كتابات و`singing` لمقاطع Listen، و`train` أو `validation`. جهّز WAV أحادي القناة PCM16، من ثانية إلى ١٥ ثانية، وسجّل النص أو كلمات الأغنية حسب الأداء المسموع. خل ملفات التحقق من جلسات أو أغانٍ مختلفة عن التدريب. استخدم صوت بدر المأذون فقط. بيانات الغناء تحتاج مسار صوت المغني المعزول.

```sh
python training/finetune_t3.py /private/manifest.jsonl --task narration --validate-only
python training/finetune_t3.py /private/manifest.jsonl --task narration \
  --model /local/chatterbox/model --reference /private/reference.wav \
  --output /private/narration-head.safetensors --device cpu
```

يحتاج التدريب Python 3.12 وChatterbox TTS 0.1.7 وملفات نموذج Chatterbox Multilingual V2 المحلية. مسار التشغيل يحجب اتصالات الشبكة على مستوى عملية Python. احتفظ بالتسجيلات والنصوص والأوزان الناتجة خارج Git.

## استخدام الأغاني

قسم الغناء في الملف يسمح بتجربة منفصلة على كلام مغنّى. Chatterbox موثّق كمحرك كلام. سكربت T3 يستقبل النص وتسجيلًا مرجعيًا، ولا يستقبل اللحن أو النوتات والإيقاع للتحكم بالأداء. توليد أغنية بلحن محدد يتطلب محرك غناء يدعم هالمدخلات وبيانات غناء مناسبة.

## حالة التحقق

نجح التحقق من بنية البيانات بمقاطع اختبار اصطناعية. تدريب صوت بدر وقياس نطق الكويتية وتجارب الغناء وربط الأوزان داخل التطبيق ما اكتملوا. APK التجريبي الموجود بالمستودع ما زال النسخة السابقة.

[Chatterbox upstream](https://github.com/resemble-ai/chatterbox)

`model-lock.json` يحدد إصدار النموذج وبصمات الملفات. ثبّت PyTorch وTorchaudio 2.6.0 من مستودع PyTorch المناسب أولًا، ثم استخدم `requirements.lock` لبيئة CPU. الضبط التجريبي ما يتضمّن تسجيلات أو أوزان خاصة.

## تجربة ببيانات عامة

```sh
python training/prepare_public_speech.py /private/fleurs-ar
python training/finetune_t3.py /private/fleurs-ar/adaptation.jsonl --task narration --validate-only
```

سكريبت التحضير يأخذ عينة قراءة عربية من Google FLEURS، ويخرج ٩ مقاطع للتدريب و٣ للتحقق، ومقطعًا منفصلًا لا يدخل في التدريب. رخصة مجموعة FLEURS هي CC BY 4.0. التجربة صغيرة ولا تثبت لهجة كويتية أو جودة إنتاج.

`render_t3.py` يشغّل نموذج Chatterbox المحلي. أعطه `--head` مع وزن الطبقة المتدربة للمقارنة مع النموذج الأساسي، وباقي المدخلات تكون نفسها في المقارنتين. راجع `--help` لخيارات الملفات.

[Google FLEURS](https://huggingface.co/datasets/google/fleurs)
