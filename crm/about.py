"""“Sobre mim” do Perfil (avaliação da Mariana de 02/12/2026, item 11).

- O intuito é a Hera conhecer melhor o criador (pets, sonhos, por que decidiu fazer LIVE...) e preparar presentes e
  surpresas personalizados. Tudo é opcional.
- As perguntas ficam em Configurações (`AboutQuestion`): as sócias editam, acrescentam e desativam. As padrão abaixo
  são criadas uma vez por agência; texto editado nunca é sobrescrito.
- Só o próprio criador grava. Leem: ele, a gestora dele (ou a gestora parceira do grupo) e as sócias. Recrutadora,
  financeiro e analista não leem (RLS em web/migrations/0024). Apagado na anonimização (LGPD).
- Texto da tela do criador passa pelo verificador de tom: sem gênero ("chamem você"), sem "gestora" (“a Hera”).
"""
from .models import AboutAnswer, AboutQuestion

MAX_LEN = 300

DEFAULT_QUESTIONS = [
    ("Como você gosta que chamem você?", "Apelido, nome artístico..."),
    ("Você tem pets? Conta os nomes 🐾", "Ex.: a Mel, uma vira-lata"),
    ("O que você mais gosta de fazer quando não está em LIVE?", ""),
    ("Comida ou doce favorito", ""),
    ("Cor favorita", ""),
    ("Um sonho seu", ""),
    ("Por que você decidiu fazer LIVE?", ""),
    ("Quer contar mais alguma coisa sobre você?", ""),
]


def ensure_questions(agency):
    """Cria as perguntas padrão na agência que ainda não tem nenhuma (nunca mexe nas que existem)."""
    if AboutQuestion.objects.filter(agency=agency).exists():
        return 0
    AboutQuestion.objects.bulk_create([AboutQuestion(agency=agency, text=t, help=h, order=i)
                                       for i, (t, h) in enumerate(DEFAULT_QUESTIONS, start=1)])
    return len(DEFAULT_QUESTIONS)


def questions(agency):
    return list(AboutQuestion.objects.filter(agency=agency, active=True))


def for_creator(creator):
    """Perguntas ativas com a resposta do criador (para a tela do Perfil)."""
    answers = {a.question_id: a.text for a in AboutAnswer.objects.filter(creator=creator)}
    return [{"q": q, "answer": answers.get(q.pk, "")} for q in questions(creator.agency)]


def save(creator, data):
    """`data`: {"q<pk>": texto}. Resposta vazia apaga a anterior. Só perguntas ativas da agência do criador.
    Devolve quantas respostas mudaram."""
    current = {a.question_id: a for a in AboutAnswer.objects.filter(creator=creator)}
    changed = 0
    for q in questions(creator.agency):
        text = (data.get(f"q{q.pk}") or "").strip()[:MAX_LEN]
        old = current.get(q.pk)
        if not text:
            if old:
                old.delete()
                changed += 1
        elif old is None:
            AboutAnswer.objects.create(creator=creator, question=q, text=text)
            changed += 1
        elif old.text != text:
            old.text = text
            old.save(update_fields=["text", "updated_at"])
            changed += 1
    return changed


def for_staff(creator):
    """Respostas preenchidas, na ordem das perguntas (para a ficha). Inclui as de pergunta desativada depois."""
    return list(AboutAnswer.objects.filter(creator=creator).select_related("question")
                .order_by("question__order", "question__pk"))


def forget(creator):
    """LGPD: apaga as respostas de quem foi anonimizado."""
    AboutAnswer.objects.filter(creator=creator).delete()
