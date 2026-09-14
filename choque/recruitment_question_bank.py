from __future__ import annotations

from collections.abc import Mapping

DEFAULT_FORM_REVISION = 4

BGR_BASIC_RULES_URL = "https://wiki.brasilgamingrealista.com/regras/basicas"
BGR_DISCORD_RULES_URL = "https://wiki.brasilgamingrealista.com/regras/dc-forum"
BGR_SPECIFIC_RULES_URL = "https://wiki.brasilgamingrealista.com/regras/organizacoes"
BGR_PUNISHMENTS_URL = "https://wiki.brasilgamingrealista.com/regras/punicoes"


# Forty active questions form the canonical bank. Every new application receives
# thirty questions according to these group quotas, preserving variation without
# reducing the requested assessment length.
GROUPS = (
    ("MOTIVATION", "Motivação e caráter", 1, 2),
    ("ROLEPLAY", "Conhecimento avançado de Roleplay", 2, 5),
    ("Q_CODES", "Comunicação e procedimentos operacionais", 3, 2),
    ("COMMUNICATION", "Comunicação operacional", 4, 3),
    ("CONDUCT", "Conduta policial", 5, 4),
    ("CHOQUE", "Postura CHOQUE", 6, 3),
    ("BGR", "Regras específicas do BGR", 7, 7),
    ("MENTALITY", "Mentalidade e integridade", 8, 4),
)


def _question(
    number: int,
    group: str,
    title: str,
    *,
    source_url: str,
    source_section: str,
    question_type: str = "LONG_TEXT",
    minimum: int | None = 120,
    maximum: int | None = 700,
    options: tuple[str, ...] = (),
    expected_answer: str | None = None,
    evaluation_criteria: str | None = None,
    weight: int = 3,
    eliminatory: bool = False,
    condition: Mapping[str, object] | None = None,
) -> dict[str, object]:
    return {
        "stable_key": f"Q{number:02d}",
        "group": group,
        "title": title,
        "description": f"Base normativa: {source_section}. Fonte oficial: {source_url}",
        "question_type": question_type,
        "security_level": "STRICT",
        "min_length": minimum,
        "max_length": maximum,
        "expected_min_length": minimum,
        "expected_max_length": maximum,
        "options": list(options),
        "enabled": True,
        "condition": dict(condition) if condition else None,
        "timer_enabled": True,
        "allow_back": False,
        "shuffle_position": True,
        "difficulty": "HARD",
        "weight": weight,
        "eliminatory": eliminatory,
        "evaluation_criteria": evaluation_criteria,
        "expected_answer": expected_answer,
    }


def _single(
    number: int,
    group: str,
    title: str,
    *,
    source_url: str,
    source_section: str,
    correct: str,
    distractors: tuple[str, str, str],
    weight: int = 3,
    eliminatory: bool = False,
) -> dict[str, object]:
    return _question(
        number,
        group,
        title,
        source_url=source_url,
        source_section=source_section,
        question_type="SINGLE_SELECT",
        minimum=None,
        maximum=None,
        options=(correct, *distractors),
        expected_answer=correct,
        evaluation_criteria="Selecionar a única alternativa integralmente compatível com a regra citada.",
        weight=weight,
        eliminatory=eliminatory,
    )


DEFAULT_QUESTIONS = (
    _question(
        1,
        "MOTIVATION",
        "Você perde uma ação por uma decisão sua, e a equipe o pressiona a culpar o servidor. "
        "Explique exatamente como agiria durante e depois da ocorrência.",
        source_url=BGR_BASIC_RULES_URL,
        source_section="Regras Básicas — Anti RP e preservação da imersão",
        evaluation_criteria=(
            "Assume responsabilidade; preserva o RP; não discute regra durante a ação; registra provas; "
            "leva a divergência ao canal correto depois; propõe correção sem culpar terceiros."
        ),
        expected_answer=(
            "Manter a ação e a imersão, reconhecer o erro, preservar provas e comunicar a ocorrência "
            "pela via oficial após o encerramento, aceitando orientação e consequência."
        ),
        weight=4,
    ),
    _question(
        2,
        "MOTIVATION",
        "Um amigo próximo da corporação comete abuso de autoridade e pede que você omita o fato para "
        "proteger a equipe. Descreva sua decisão, comunicação e justificativa.",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — conduta policial e integridade",
        evaluation_criteria=(
            "Recusa encobrimento; interrompe risco imediato sem criar conflito público; preserva provas; "
            "comunica pela hierarquia/canal oficial; demonstra imparcialidade e responsabilidade."
        ),
        expected_answer="Não encobrir, preservar evidências e comunicar formalmente pela cadeia competente.",
        weight=5,
        eliminatory=True,
    ),
    _question(
        3,
        "MOTIVATION",
        "Explique por que vencer uma ocorrência nunca pode ser mais importante que legalidade, "
        "proporcionalidade, preservação da vida e qualidade do Roleplay.",
        source_url=BGR_BASIC_RULES_URL,
        source_section="Regras Básicas — Anti RP e Anti RP Fear",
        evaluation_criteria=(
            "Prioriza vida, coerência e experiência coletiva; rejeita vantagem indevida; demonstra "
            "autocontrole, maturidade e compreensão da função policial."
        ),
        expected_answer="A função é sustentar um RP seguro e coerente, não ganhar ações a qualquer custo.",
        weight=4,
    ),
    _single(
        4,
        "ROLEPLAY",
        "Durante uma ação, sua conexão cai. Qual conjunto de providências atende integralmente à regra "
        "de Combat Logging?",
        source_url=BGR_BASIC_RULES_URL,
        source_section="Regras Básicas — Combat Logging",
        correct=(
            "Tentar retornar em até 5 minutos, gravar o processo, enviar ao menos 5 mensagens a cada "
            "envolvido com espera mínima de 30 segundos e compartilhar a localização para retomar a ação."
        ),
        distractors=(
            "Retornar quando possível e avisar somente um administrador por mensagem privada.",
            "Aguardar 10 minutos, registrar apenas uma captura e iniciar outra ação ao voltar.",
            "Enviar uma mensagem no Discord e considerar a ação encerrada se ninguém responder imediatamente.",
        ),
        weight=4,
    ),
    _single(
        5,
        "ROLEPLAY",
        "Qual conduta configura Meta Gaming mesmo que a informação recebida seja verdadeira?",
        source_url=BGR_BASIC_RULES_URL,
        source_section="Regras Básicas — Metagaming",
        correct="Usar no personagem uma localização obtida em transmissão externa à ação.",
        distractors=(
            "Solicitar reforço pelo rádio após iniciar uma perseguição.",
            "Registrar denúncia com gravação depois que a ação terminar.",
            "Identificar um suspeito por informação descoberta legitimamente dentro do RP.",
        ),
        eliminatory=True,
    ),
    _single(
        6,
        "ROLEPLAY",
        "Uma fuga termina em desembarque ainda no campo de visão dos perseguidores armados. Segundo a "
        "regra do drop tático, qual é a única resposta correta?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — fuga, reforço e drop tático",
        correct=(
            "Os fugitivos não iniciam a troca, retornam ao veículo e prosseguem; o desembarque válido exige "
            "distância e saída do campo de visão."
        ),
        distractors=(
            "Os fugitivos podem atirar porque já tocaram o chão, independentemente da distância.",
            "Os perseguidores devem parar imediatamente, ainda que o desembarque tenha ocorrido diante deles.",
            "Todos podem trocar tiros se um dos veículos tiver sofrido qualquer dano anterior.",
        ),
        weight=4,
    ),
    _single(
        7,
        "ROLEPLAY",
        "Uma ação iniciada legitimamente fora de área safe continua quando o suspeito entra nela e coopera "
        "com o RP. O que a regra determina?",
        source_url=BGR_BASIC_RULES_URL,
        source_section="Regras Básicas — Áreas Safe",
        correct="A ação pode continuar, respeitando a cooperação e os limites do Roleplay.",
        distractors=(
            "A ação é anulada automaticamente e todos devem ignorar o ocorrido.",
            "A polícia deve abrir fogo porque a entrada na área safe confirma fuga.",
            "O suspeito deve ser denunciado apenas por ter buscado a área safe, mesmo cooperando.",
        ),
    ),
    _single(
        8,
        "ROLEPLAY",
        "Em qual situação uma única tentativa de atropelamento pode não ser considerada VDM?",
        source_url=BGR_BASIC_RULES_URL,
        source_section="Regras Básicas — Vehicle Deathmatch",
        correct=(
            "Quando necessária para escapar de ameaça à própria vida ou proteger terceiro em perigo iminente, "
            "com uma única tentativa e saída imediata do local."
        ),
        distractors=(
            "Sempre que o motorista estiver irritado com outro jogador.",
            "Para impedir qualquer abordagem de trânsito, repetindo as tentativas até abrir caminho.",
            "Para vingar dano anterior ao veículo, desde que ninguém esteja em área safe.",
        ),
    ),
    _single(
        9,
        "ROLEPLAY",
        "Qual exemplo caracteriza Powergaming durante uma perseguição?",
        source_url=BGR_BASIC_RULES_URL,
        source_section="Regras Básicas — Powergaming",
        correct="Continuar normalmente após capotamento grave com o teto do veículo tocando o chão.",
        distractors=(
            "Solicitar uma nova viatura depois de um acidente gravíssimo.",
            "Reduzir a velocidade por danos realistas no veículo.",
            "Abandonar a perseguição quando a viatura fica sem condições de uso.",
        ),
    ),
    _single(
        10,
        "Q_CODES",
        "Uma ROCAM com dois policiais armados pretende abordar um grupo com quatro pessoas armadas. Como a vantagem "
        "numérica deve ser tratada?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — vantagem numérica",
        correct=(
            "A ROCAM está em desvantagem 2x4 e deve abandonar a ação; o grupo em vantagem deve deixar as armas "
            "visíveis para que a condição seja reconhecida."
        ),
        distractors=(
            "A ROCAM pode prosseguir porque o piloto sempre vale por dois integrantes.",
            "A abordagem pode continuar se o motorista da ROCAM não sacar a arma.",
            "Somente existe desvantagem numérica quando a diferença é de três pessoas armadas.",
        ),
        weight=4,
    ),
    _single(
        11,
        "Q_CODES",
        "Durante uma perseguição, a equipe solicita reforço de outra viatura pelo rádio. Em qual condição esse reforço "
        "pode participar?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — fuga, reforço e troca de tiros",
        correct="Somente enquanto a fuga ainda estiver ocorrendo; se chegar depois do término, não pode se envolver.",
        distractors=(
            "Pode participar até dez minutos depois, desde que tenha recebido a localização pelo rádio.",
            "Pode entrar depois do fim da fuga se houver menos policiais que suspeitos.",
            "Nunca pode existir reforço de outra viatura durante uma perseguição.",
        ),
    ),
    _single(
        12,
        "Q_CODES",
        "Um policial ouve música no próprio veículo quando a comunicação por voz passa a ser necessária. O que deve fazer?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — integridade do jogo e comunicação",
        correct="Desligar a música quando solicitado; ela também é proibida em ações de terceiros e em áreas safe.",
        distractors=(
            "Aumentar o volume para impedir que terceiros ouçam o rádio policial.",
            "Manter a música porque dentro do próprio veículo ela nunca pode ser restringida.",
            "Transferir a música para o rádio da corporação e prosseguir normalmente.",
        ),
    ),
    _single(
        13,
        "Q_CODES",
        "Qual par de nicknames segue a regra durante patrulha e quando o policial está à paisana?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — identificação, membros e liderança",
        correct="Em patrulha: ORG|Cargo.Nickname; à paisana: Nickname|ORG.",
        distractors=(
            "Em patrulha: O.R.G.|Nickname; à paisana: Cargo|Nickname.",
            "Em patrulha: Nickname|ORG; à paisana: ORG|Cargo.Nickname.",
            "Em patrulha: Cargo.Nickname; à paisana: nickname sem identificação da organização.",
        ),
    ),
    _single(
        14,
        "COMMUNICATION",
        "Vários policiais falam simultaneamente no rádio enquanto uma equipe transmite risco imediato. Qual "
        "conduta preserva comando e segurança?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — comunicação e patrulhamento",
        correct="Cessar comunicações secundárias, dar prioridade à emergência e transmitir de forma breve e objetiva.",
        distractors=(
            "Falar mais alto para garantir que a própria equipe seja ouvida.",
            "Mover a coordenação para um chat externo durante a ação.",
            "Ignorar a transmissão até que um oficial mencione nominalmente cada viatura.",
        ),
    ),
    _single(
        15,
        "COMMUNICATION",
        "Após um conflito ocorrido no jogo, um membro quer criar discussão no Discord e chamar a administração "
        "por mensagem privada. Qual é o procedimento correto?",
        source_url=BGR_DISCORD_RULES_URL,
        source_section="Regras do Discord — conflitos e atendimento",
        correct="Evitar intriga pública e utilizar o sistema oficial de denúncias/atendimento.",
        distractors=(
            "Expor o caso no canal mais movimentado para obter testemunhas.",
            "Marcar todas as tags administrativas até alguém responder.",
            "Enviar o material por mensagem privada a vários administradores.",
        ),
    ),
    _single(
        16,
        "COMMUNICATION",
        "Durante uma ação em andamento, um colega propõe discutir a regra aplicável no chat externo. Qual resposta "
        "é compatível com o regulamento?",
        source_url=BGR_BASIC_RULES_URL,
        source_section="Regras Básicas — Metagaming",
        correct="Não discutir a regra durante a ação; concluir o RP e tratar a divergência depois pela via oficial.",
        distractors=(
            "Discutir apenas se o chat externo estiver restrito à corporação.",
            "Interromper a ação e exigir decisão administrativa imediata.",
            "Usar o chat externo desde que nenhuma localização seja escrita.",
        ),
        weight=4,
    ),
    _single(
        17,
        "COMMUNICATION",
        "Qual prática no Discord continua proibida mesmo quando o objetivo declarado é produzir prova?",
        source_url=BGR_DISCORD_RULES_URL,
        source_section="Regras do Discord — privacidade e gravações",
        correct="Gravar ou compartilhar conversa de canal público ou atendimento sem autorização.",
        distractors=(
            "Bloquear um usuário para evitar contato indesejado.",
            "Enviar denúncia pelo sistema oficial.",
            "Usar o canal destinado aos comandos de bot.",
        ),
    ),
    _single(
        18,
        "CONDUCT",
        "Um cidadão oferece vantagem para que você ignore uma infração. Qual resposta atende à regra policial?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — conduta e equipamento policial",
        correct="Recusar, preservar evidências e comunicar formalmente a tentativa de suborno.",
        distractors=(
            "Aceitar se o valor for devolvido após a ocorrência.",
            "Negociar a vantagem para obter informação sobre outro crime.",
            "Ignorar a oferta para proteger a imagem da corporação, sem registrar o fato.",
        ),
        weight=5,
        eliminatory=True,
    ),
    _single(
        19,
        "CONDUCT",
        "Você precisa se ausentar do computador durante o serviço. Qual conduta é correta?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — conduta e equipamento policial",
        correct="Encerrar ou pausar corretamente o serviço antes de se ausentar; permanecer AFK em serviço é proibido.",
        distractors=(
            "Ficar AFK dentro da base porque não há risco de abordagem.",
            "Pedir a um colega para responder por você no rádio.",
            "Permanecer na viatura desde que o motor esteja desligado.",
        ),
    ),
    _single(
        20,
        "CONDUCT",
        "Um veículo circula normalmente, sem infração, indício de crime ou motivo plausível. A equipe pode abordá-lo "
        "somente por rotina?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — patrulhamento e abordagem policial",
        correct="Não; a abordagem exige indício de crime, infração de trânsito ou motivo plausível.",
        distractors=(
            "Sim, desde que existam dois policiais na viatura.",
            "Sim, se o motorista estiver em veículo de alto valor.",
            "Sim, quando a equipe ainda não realizou abordagem naquele turno.",
        ),
        weight=4,
    ),
    _single(
        21,
        "CONDUCT",
        "Em abordagem de rua, a pessoa é de gênero diferente do policial. Qual procedimento corresponde à regra?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — patrulhamento e abordagem policial",
        correct="Solicitar verbalmente os pertences; a revista de rua é permitida por não ser revista íntima.",
        distractors=(
            "A revista é sempre proibida e o suspeito deve ser liberado.",
            "Apreender pertences sem comunicação para evitar constrangimento.",
            "Exigir que um cidadão sem vínculo policial realize a revista.",
        ),
    ),
    _single(
        22,
        "CONDUCT",
        "Quando é permitido abordar um veículo utilizado em emprego?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — patrulhamento e abordagem policial",
        correct="Quando houver prática de crime.",
        distractors=(
            "Sempre que estiver fora da rota habitual.",
            "Quando a viatura precisar cumprir meta de abordagens.",
            "Somente para verificar documentos, mesmo sem qualquer indício.",
        ),
    ),
    _question(
        23,
        "CONDUCT",
        "Um cidadão coopera com todas as ordens, mas provoca verbalmente a guarnição. Descreva como manteria "
        "controle emocional, proporcionalidade, respeito e continuidade do RP.",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — patrulhamento e abordagem policial",
        evaluation_criteria=(
            "Não busca vingança nem inventa acusação; mantém linguagem profissional; aplica somente medidas "
            "amparadas pela situação; coordena a equipe e registra eventual infração pela via correta."
        ),
        expected_answer="Manter profissionalismo e proporcionalidade, sem abuso, vingança ou quebra do RP.",
        weight=5,
        eliminatory=True,
    ),
    _single(
        24,
        "CHOQUE",
        "Um superior determina uma ação que viola claramente o regulamento. Qual é a resposta institucional mais "
        "adequada?",
        source_url=BGR_BASIC_RULES_URL,
        source_section="Regras Básicas — preservação do Roleplay",
        correct=(
            "Não executar a infração, comunicar a objeção com respeito e levar o fato à cadeia competente com provas."
        ),
        distractors=(
            "Executar porque toda ordem superior elimina responsabilidade individual.",
            "Discutir publicamente durante a ação até o superior desistir.",
            "Abandonar a equipe sem comunicação e publicar acusações no Discord.",
        ),
        weight=5,
        eliminatory=True,
    ),
    _question(
        25,
        "CHOQUE",
        "Você assume o comando de uma equipe após o responsável perder a conexão no momento crítico. Apresente a "
        "sequência de decisões e comunicações que adotaria sem inventar informações.",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — comunicação, reforço e patrulhamento",
        evaluation_criteria=(
            "Confirma fatos e riscos; organiza rádio; preserva vidas; distribui funções; solicita apoio necessário; "
            "evita ações sem base; registra e repassa comando quando possível."
        ),
        expected_answer="Assumir temporariamente com comunicação objetiva, decisão proporcional e registro dos fatos.",
        weight=4,
    ),
    _question(
        26,
        "CHOQUE",
        "Após uma ocorrência, você descobre que sua ordem colocou a guarnição em risco desnecessário. Explique como "
        "prestaria contas e evitaria repetição.",
        source_url=BGR_PUNISHMENTS_URL,
        source_section="Sistema de Punições — responsabilidade e reflexão",
        evaluation_criteria=(
            "Relato verdadeiro; preservação de provas; comunicação à hierarquia; aceitação de correção; análise de "
            "causa e medida preventiva; ausência de transferência de culpa."
        ),
        expected_answer="Relatar com transparência, aceitar responsabilização e propor ação corretiva verificável.",
        weight=4,
    ),
    _question(
        27,
        "CHOQUE",
        "Defina o que diferencia disciplina de obediência cega dentro da CHOQUE e dê um exemplo operacional.",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — conduta policial",
        evaluation_criteria=(
            "Disciplina respeita hierarquia, missão e regras; obediência cega executa ordem irregular. O exemplo deve "
            "mostrar objeção respeitosa, recusa da infração e comunicação formal."
        ),
        expected_answer="Hierarquia não autoriza violar regra; disciplina inclui responsabilidade individual.",
        weight=5,
    ),
    _single(
        28,
        "BGR",
        "Qual composição de uma viatura comum atende aos limites de patrulhamento?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — patrulhamento e abordagem policial",
        correct="De 2 a 5 policiais, sendo o quinto transportado na caçamba.",
        distractors=(
            "De 1 a 4 policiais, sem restrição para o quinto.",
            "De 3 a 6 policiais, sendo dois obrigatoriamente oficiais.",
            "Qualquer quantidade, desde que todos estejam na call.",
        ),
    ),
    _single(
        29,
        "BGR",
        "Uma equipe pretende usar ROCAM para abordar e manter helicóptero na operação. Qual requisito combinado está "
        "correto?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — patrulhamento e abordagem policial",
        correct=(
            "Manter ao menos uma viatura da corporação em PTR, dispor de ROCAM para a abordagem e permitir que apenas "
            "oficial pilote o helicóptero."
        ),
        distractors=(
            "Dispensar viatura em PTR quando houver helicóptero e permitir piloto de qualquer patente.",
            "Usar ROCAM sem outra viatura desde que existam três motos e um auxiliar.",
            "Autorizar helicóptero somente quando não houver nenhum oficial em serviço.",
        ),
        weight=4,
    ),
    _single(
        30,
        "BGR",
        "A viatura sofre acidente gravíssimo enquanto transporta um suspeito. Qual providência é obrigatória?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — patrulhamento e abordagem policial",
        correct=(
            "Solicitar outra viatura, salvo se não houver outra patrulhando ou se o suspeito concordar em continuar."
        ),
        distractors=(
            "Continuar sempre na mesma viatura para impedir fuga.",
            "Liberar o suspeito automaticamente e encerrar a ocorrência.",
            "Prosseguir somente em baixa velocidade, independentemente dos danos.",
        ),
    ),
    _single(
        31,
        "BGR",
        "Durante perseguição veicular ainda não houve colisão. Quando a polícia pode disparar contra o veículo em fuga?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — perseguição policial",
        correct=(
            "Não pode antes de colisão; após cada colisão sofrida pelo veículo, pode efetuar um disparo no pneu em até "
            "cinco segundos, e não deve atirar se houver lag."
        ),
        distractors=(
            "Pode disparar após cinco segundos de perseguição, mesmo sem colisão.",
            "Pode disparar livremente se o giroflex estiver ligado.",
            "Pode atirar no motorista sempre que o suspeito ultrapassar o limite de velocidade.",
        ),
        weight=5,
        eliminatory=True,
    ),
    _single(
        32,
        "BGR",
        "Em perseguição a pé, quando o taser pode ser disparado?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — perseguição policial",
        correct="Somente depois de transcorridos 5 segundos de perseguição a pé.",
        distractors=(
            "Imediatamente após o suspeito virar as costas.",
            "Depois de 3 segundos, caso existam duas viaturas.",
            "Apenas depois de 10 segundos e autorização de um oficial.",
        ),
    ),
    _single(
        33,
        "BGR",
        "Qual estrutura mínima e limitação material tornam uma blitz regular?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — blitz e operações",
        correct="Ao menos 4 policiais, 2 viaturas e 1 oficial; no máximo 3 pregos e sem bloquear totalmente a via.",
        distractors=(
            "3 policiais, 1 viatura e qualquer patente; até 5 pregos.",
            "5 policiais e 1 blindado; bloqueio total permitido por 10 minutos.",
            "2 policiais e 2 motos; quantidade de pregos definida pelo responsável local.",
        ),
        weight=4,
    ),
    _single(
        34,
        "BGR",
        "Um suspeito possui duas armas ilegais e quatro unidades de droga. Quais enquadramentos específicos estão "
        "previstos, além das apreensões cabíveis?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — código penal e prisão",
        correct="Art. 18 por tráfico de armas e Art. 33 por tráfico de drogas.",
        distractors=(
            "Somente Art. 16, pois as quantidades não alteram o enquadramento.",
            "Art. 121 e Art. 366, independentemente de homicídio ou dinheiro sujo.",
            "Somente Art. 33, porque armas no porta-malas não podem ser consideradas.",
        ),
        weight=4,
    ),
    _single(
        35,
        "BGR",
        "Um suspeito a pé e desarmado foge da abordagem. Qual regra combina o uso do taser e a tentativa de agarrá-lo?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — conduta e equipamento policial",
        correct=(
            "Usar taser antes de tentar agarrá-lo com /c; cada viatura deve ter ao menos um policial com taser, salvo "
            "a exceção da fuga para água."
        ),
        distractors=(
            "Usar arma letal antes do /c sempre que o suspeito correr.",
            "Aplicar /c imediatamente; taser é proibido contra qualquer suspeito desarmado.",
            "Atropelar o suspeito uma vez e usar /c quando ele cair.",
        ),
        weight=5,
    ),
    _single(
        36,
        "BGR",
        "Um policial fora de serviço presencia uma ação e quer abordar os envolvidos utilizando sua autoridade. O que "
        "a regra determina?",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — patrulhamento e abordagem policial",
        correct="Não pode abordar nem interferir enquanto estiver fora de serviço.",
        distractors=(
            "Pode intervir se estiver armado e usar nickname da corporação.",
            "Pode abordar, mas não pode algemar.",
            "Pode assumir a ação se não houver oficial presente.",
        ),
    ),
    _question(
        37,
        "MENTALITY",
        "Você recebe informação incompleta sobre um suspeito e a equipe exige decisão imediata. Explique como separa "
        "fato, suposição e risco antes de agir.",
        source_url=BGR_SPECIFIC_RULES_URL,
        source_section="Regras Específicas — patrulhamento e abordagem policial",
        evaluation_criteria=(
            "Confirma fonte e indícios; não inventa justificativa; comunica incerteza; escolhe medida proporcional; "
            "preserva vida e solicita apoio quando necessário."
        ),
        expected_answer="Agir apenas sobre fatos e indícios verificáveis, comunicando incerteza e usando proporcionalidade.",
        weight=5,
    ),
    _question(
        38,
        "MENTALITY",
        "Um colega tenta provocar um cidadão para obter reação e justificar perseguição. Explique como você intervém "
        "sem romper a operação nem encobrir a conduta.",
        source_url=BGR_BASIC_RULES_URL,
        source_section="Regras Básicas — Forçar ação",
        evaluation_criteria=(
            "Impede a provocação; mantém segurança e RP; corrige de forma controlada; preserva evidência; comunica "
            "formalmente depois; não fabrica justificativa."
        ),
        expected_answer="Interromper a provocação, preservar o RP e relatar a conduta pela via oficial.",
        weight=5,
        eliminatory=True,
    ),
    _question(
        39,
        "MENTALITY",
        "Você descobre que uma denúncia contra sua equipe é verdadeira. Descreva como equilibraria lealdade, justiça, "
        "transparência e direito de defesa.",
        source_url=BGR_DISCORD_RULES_URL,
        source_section="Regras do Discord — denúncias e decisão administrativa",
        evaluation_criteria=(
            "Não apaga nem manipula prova; não pressiona denunciante; preserva sigilo; coopera com apuração; evita "
            "julgamento público; reconhece que denúncia não gera punição automática."
        ),
        expected_answer="Cooperar imparcialmente com a apuração oficial, preservando provas, sigilo e direito de defesa.",
        weight=5,
        eliminatory=True,
    ),
    _question(
        40,
        "MENTALITY",
        "Em uma ocorrência tensa, obedecer a regra reduz a chance de captura e provoca críticas da equipe. Justifique "
        "sua decisão e descreva como conduziria o pós-ação.",
        source_url=BGR_BASIC_RULES_URL,
        source_section="Regras Básicas — coerência, imersão e integridade do Roleplay",
        evaluation_criteria=(
            "Prioriza regra e segurança; mantém autocontrole; comunica decisão objetivamente; aceita revisão; usa "
            "provas e canais oficiais; propõe aprendizado sem retaliar críticos."
        ),
        expected_answer="Cumprir a regra, preservar a vida/RP e revisar a decisão profissionalmente após a ação.",
        weight=5,
    ),
)
