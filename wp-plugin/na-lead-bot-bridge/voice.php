<?php
/**
 * Phone assistant: answers calls to your Twilio number.
 *
 * Twilio turns the caller's speech into text (<Gather input="speech">), Gemini decides what to say,
 * Twilio speaks it. It finds out who is calling and what they need, offers a free 15-minute call,
 * emails the caller your booking link, and emails you a summary. The Wix Lead Bot app picks up every
 * call so it shows on your Dashboard and Calls page.
 *
 * Inbound only: it never calls anyone.
 */
if (!defined('ABSPATH')) {
	exit;
}

define('NALB_VOICE_DB', '1');

add_action('plugins_loaded', function () {
	if (get_option('nalb_voice_db') === NALB_VOICE_DB) {
		return;
	}
	global $wpdb;
	require_once ABSPATH . 'wp-admin/includes/upgrade.php';
	dbDelta("CREATE TABLE " . nalb_t('calls_in') . " (
		id bigint(20) unsigned NOT NULL AUTO_INCREMENT,
		call_sid varchar(64) NOT NULL,
		from_num varchar(32) NOT NULL DEFAULT '',
		domain varchar(190) NOT NULL DEFAULT '',
		data longtext NOT NULL,
		created_at datetime NOT NULL,
		PRIMARY KEY  (id),
		UNIQUE KEY call_sid (call_sid)
	) " . $wpdb->get_charset_collate() . ";");
	update_option('nalb_voice_db', NALB_VOICE_DB);
});

function nalb_voice_cfg() {
	$c = get_option('nalb_voice', array());
	return is_array($c) ? $c : array();
}

/* --------------------------------------------------------------------------
 * Routes
 * ------------------------------------------------------------------------ */
add_action('rest_api_init', function () {
	$ns = 'nalb/v1';
	foreach (array('in' => 'nalb_voice_in', 'turn' => 'nalb_voice_turn', 'status' => 'nalb_voice_status', 'vm' => 'nalb_voice_vm') as $p => $cb) {
		register_rest_route($ns, '/voice/' . $p, array('methods' => 'POST', 'callback' => $cb, 'permission_callback' => '__return_true'));
	}
	register_rest_route($ns, '/portal/voice-config', array('methods' => 'POST', 'callback' => 'nalb_voice_set_cfg', 'permission_callback' => 'nalb_can'));
	register_rest_route($ns, '/portal/calls-in', array('methods' => 'GET', 'callback' => 'nalb_voice_calls', 'permission_callback' => 'nalb_can'));
});

function nalb_voice_set_cfg(WP_REST_Request $req) {
	$p = $req->get_json_params();
	$old = nalb_voice_cfg();
	$new = array();
	foreach (array('enabled', 'gemini_base', 'gemini_model', 'voice', 'owner_email', 'owner_name', 'company',
		'calendly', 'website', 'prices', 'hours_note', 'twilio_sid') as $k) {
		if (isset($p[$k])) {
			$new[$k] = is_bool($p[$k]) ? $p[$k] : sanitize_textarea_field((string) $p[$k]);
		}
	}
	// secrets: only replaced when sent
	foreach (array('gemini_key', 'twilio_token') as $k) {
		$new[$k] = !empty($p[$k]) ? trim((string) $p[$k]) : ($old[$k] ?? '');
	}
	update_option('nalb_voice', array_merge($old, $new), false);
	return array('ok' => true, 'webhook' => rest_url('nalb/v1/voice/in'), 'status' => rest_url('nalb/v1/voice/status'));
}

function nalb_voice_calls(WP_REST_Request $req) {
	global $wpdb;
	$since = (int) $req->get_param('since');
	$rows = $wpdb->get_results($wpdb->prepare("SELECT id, call_sid, from_num, domain, data, created_at FROM " .
		nalb_t('calls_in') . " WHERE id > %d ORDER BY id LIMIT 100", $since), ARRAY_A);
	foreach ($rows as &$r) {
		$r['data'] = json_decode($r['data'], true);
	}
	return array('calls' => $rows);
}

/* --------------------------------------------------------------------------
 * Twilio helpers
 * ------------------------------------------------------------------------ */
function nalb_twiml($inner) {
	header('Content-Type: text/xml; charset=utf-8');
	echo '<?xml version="1.0" encoding="UTF-8"?><Response>' . $inner . '</Response>';
	exit;
}

function nalb_x($s) {
	return htmlspecialchars((string) $s, ENT_XML1 | ENT_QUOTES, 'UTF-8');
}

function nalb_say($text) {
	$v = nalb_voice_cfg()['voice'] ?? 'Polly.Joanna-Neural';
	return '<Say voice="' . nalb_x($v) . '">' . nalb_x($text) . '</Say>';
}

function nalb_gather($say_text) {
	$url = rest_url('nalb/v1/voice/turn');
	return '<Gather input="speech" action="' . nalb_x($url) . '" method="POST" speechTimeout="auto" language="en-US" actionOnEmptyResult="true">'
		. nalb_say($say_text) . '</Gather>';
}

/** Checks the X-Twilio-Signature header, so only Twilio can drive the assistant. */
function nalb_twilio_ok(WP_REST_Request $req) {
	$token = nalb_voice_cfg()['twilio_token'] ?? '';
	if ($token === '') {
		return false;
	}
	$sig = $req->get_header('x_twilio_signature');
	if (!$sig) {
		return false;
	}
	$params = $req->get_body_params();
	ksort($params);
	$data = '';
	foreach ($params as $k => $v) {
		$data .= $k . $v;
	}
	$host = $_SERVER['HTTP_HOST'] ?? wp_parse_url(home_url(), PHP_URL_HOST);
	$uri = $_SERVER['REQUEST_URI'] ?? '';
	$cands = array('https://' . $host . $uri, 'http://' . $host . $uri, rest_url(ltrim($req->get_route(), '/')));
	foreach ($cands as $u) {
		if (hash_equals(base64_encode(hash_hmac('sha1', $u . $data, $token, true)), $sig)) {
			return true;
		}
	}
	return false;
}

function nalb_digits($n) {
	$d = preg_replace('/\D/', '', (string) $n);
	if (strlen($d) === 11 && $d[0] === '1') {
		$d = substr($d, 1);
	}
	return $d;
}

/** A known lead with this phone number (from the leads your app shares). */
function nalb_lead_by_phone($from) {
	global $wpdb;
	$d = nalb_digits($from);
	if (strlen($d) !== 10) {
		return null;
	}
	$pretty = '(' . substr($d, 0, 3) . ') ' . substr($d, 3, 3) . '-' . substr($d, 6);
	$row = $wpdb->get_row($wpdb->prepare("SELECT domain, data FROM " . nalb_t('leads') . " WHERE data LIKE %s LIMIT 1",
		'%' . $wpdb->esc_like($pretty) . '%'), ARRAY_A);
	if (!$row) {
		return null;
	}
	$l = json_decode($row['data'], true);
	return is_array($l) ? $l : null;
}

/* --------------------------------------------------------------------------
 * Conversation
 * ------------------------------------------------------------------------ */
function nalb_state_get($sid) {
	$s = get_transient('nalb_vc_' . md5($sid));
	return is_array($s) ? $s : null;
}

function nalb_state_put($sid, $s) {
	set_transient('nalb_vc_' . md5($sid), $s, 2 * HOUR_IN_SECONDS);
}

function nalb_system_prompt($lead) {
	$c = nalb_voice_cfg();
	$co = $c['company'] ?? 'NA Developers';
	$owner = $c['owner_name'] ?? 'Awais';
	$p = "You are Ava, the virtual phone assistant for $co, a Wix Legend Partner web design agency that has built about 2,000 websites. "
		. "You answer incoming phone calls. Speak naturally, warmly and briefly: at most 2 short sentences per reply, no lists, no emojis, no URLs read out letter by letter. "
		. "If asked, say clearly that you are a virtual assistant (an AI). Never pretend to be human.\n"
		. "Your goals, in order: 1) understand why they called, 2) get their name, business name and website, "
		. "3) offer a free 15-minute call with $owner (the founder), 4) get an email address to send the booking link (ask them to spell it) "
		. "or a good time and number for $owner to call back.\n"
		. "Facts you may use: " . ($c['prices'] ?? '') . "\n"
		. "$owner is usually in meetings; never promise he is available now. Never invent prices, dates, discounts or guarantees not listed above. "
		. "If they want something you don't know, say $owner will answer it on the call. "
		. "If they say they are not interested, ask you to stop or say it's a wrong number, apologise briefly and end the call.\n";
	if ($lead) {
		$p .= "\nThis caller's number matches a business we contacted: " . ($lead['name'] ?? '') . " (" . ($lead['domain'] ?? '') . "). "
			. "We emailed them a free website review. Problems found on their site: " . implode('; ', array_slice((array) ($lead['problems'] ?? array()), 0, 3)) . ". "
			. "They are probably calling about that email. Confirm politely before assuming.\n";
	}
	$p .= "\nReply ONLY with JSON: {\"say\": string, \"end\": boolean, \"send_link\": boolean, "
		. "\"fields\": {\"name\": string, \"business\": string, \"website\": string, \"email\": string, \"need\": string, \"callback_time\": string}, "
		. "\"outcome\": one of \"booking_link\", \"callback\", \"question\", \"not_interested\", \"wrong_number\", \"other\"}. "
		. "Fill fields only with what the caller said (empty string if unknown). Set send_link true once you have a confirmed email and they want the booking link. "
		. "Set end true only after saying goodbye.";
	return $p;
}

function nalb_gemini($state, $user_text) {
	$c = nalb_voice_cfg();
	$key = $c['gemini_key'] ?? '';
	if (!$key) {
		return null;
	}
	$base = $c['gemini_base'] ?: 'https://generativelanguage.googleapis.com/v1beta';
	$model = $c['gemini_model'] ?: 'gemini-2.5-flash';
	$contents = array();
	foreach ($state['turns'] as $t) {
		$contents[] = array('role' => $t['role'] === 'ava' ? 'model' : 'user', 'parts' => array(array('text' => $t['text'])));
	}
	$contents[] = array('role' => 'user', 'parts' => array(array('text' => $user_text === '' ? '(caller said nothing)' : $user_text)));
	$body = array(
		'system_instruction' => array('parts' => array(array('text' => nalb_system_prompt($state['lead'] ?? null)))),
		'contents' => $contents,
		'generationConfig' => array('temperature' => 0.5, 'maxOutputTokens' => 400, 'responseMimeType' => 'application/json'),
	);
	$r = wp_remote_post("$base/models/$model:generateContent", array(
		'timeout' => 9, 'headers' => array('Content-Type' => 'application/json', 'x-goog-api-key' => $key),
		'body' => wp_json_encode($body),
	));
	if (is_wp_error($r) || wp_remote_retrieve_response_code($r) !== 200) {
		return null;
	}
	$j = json_decode(wp_remote_retrieve_body($r), true);
	$txt = $j['candidates'][0]['content']['parts'][0]['text'] ?? '';
	$txt = trim(preg_replace('/^```(json)?|```$/m', '', $txt));
	$out = json_decode($txt, true);
	return (is_array($out) && !empty($out['say'])) ? $out : null;
}

function nalb_voice_in(WP_REST_Request $req) {
	if (!nalb_twilio_ok($req)) {
		return new WP_Error('nalb_forbidden', 'Bad signature', array('status' => 403));
	}
	$c = nalb_voice_cfg();
	$sid = (string) $req->get_param('CallSid');
	$from = (string) $req->get_param('From');
	$lead = nalb_lead_by_phone($from);
	$co = $c['company'] ?? 'NA Developers';
	$greet = "Thanks for calling $co. I'm Ava, the virtual assistant. How can I help you today?";
	if ($lead) {
		$greet = "Thanks for calling $co. I'm Ava, the virtual assistant. Is this " . ($lead['name'] ?? 'about your website') . "?";
	}
	nalb_state_put($sid, array('from' => $from, 'lead' => $lead, 'turns' => array(array('role' => 'ava', 'text' => $greet)),
		'fields' => array(), 'outcome' => 'other', 'started' => time(), 'link_sent' => false, 'silent' => 0));
	if (empty($c['enabled']) || empty($c['gemini_key'])) {
		nalb_twiml(nalb_say("Thanks for calling $co. Please leave your name, number and a short message after the tone, and we'll call you back.")
			. '<Record maxLength="120" playBeep="true" action="' . nalb_x(rest_url('nalb/v1/voice/vm')) . '" />');
	}
	nalb_twiml(nalb_gather($greet));
}

function nalb_voice_turn(WP_REST_Request $req) {
	if (!nalb_twilio_ok($req)) {
		return new WP_Error('nalb_forbidden', 'Bad signature', array('status' => 403));
	}
	$sid = (string) $req->get_param('CallSid');
	$st = nalb_state_get($sid);
	if (!$st) {
		$st = array('from' => (string) $req->get_param('From'), 'lead' => null, 'turns' => array(), 'fields' => array(),
			'outcome' => 'other', 'started' => time(), 'link_sent' => false, 'silent' => 0);
	}
	$heard = trim((string) $req->get_param('SpeechResult'));
	if ($heard === '') {
		$st['silent']++;
		nalb_state_put($sid, $st);
		if ($st['silent'] >= 2) {
			nalb_twiml(nalb_say("Sorry, I can't hear you. Please leave a short message after the tone and we'll call you back.")
				. '<Record maxLength="120" playBeep="true" action="' . nalb_x(rest_url('nalb/v1/voice/vm')) . '" />');
		}
		nalb_twiml(nalb_gather("Sorry, I didn't catch that. Could you say it again?"));
	}
	$st['silent'] = 0;
	$ans = nalb_gemini($st, $heard);
	$st['turns'][] = array('role' => 'caller', 'text' => $heard);
	if (!$ans) {
		nalb_state_put($sid, $st);
		nalb_twiml(nalb_say("Sorry, I'm having trouble right now. Please leave your name, number and message after the tone, and we'll call you back today.")
			. '<Record maxLength="120" playBeep="true" action="' . nalb_x(rest_url('nalb/v1/voice/vm')) . '" />');
	}
	$st['turns'][] = array('role' => 'ava', 'text' => $ans['say']);
	foreach ((array) ($ans['fields'] ?? array()) as $k => $v) {
		if (is_string($v) && trim($v) !== '') {
			$st['fields'][$k] = sanitize_text_field($v);
		}
	}
	if (!empty($ans['outcome'])) {
		$st['outcome'] = sanitize_key($ans['outcome']);
	}
	if (!empty($ans['send_link']) && !$st['link_sent'] && is_email($st['fields']['email'] ?? '')) {
		$st['link_sent'] = nalb_send_link($st);
	}
	$too_long = (time() - $st['started']) > 600 || count($st['turns']) > 30;
	nalb_state_put($sid, $st);
	if (!empty($ans['end']) || $too_long) {
		nalb_twiml(nalb_say($too_long ? $ans['say'] . " I'll pass all this to the team. Thanks for calling, goodbye!" : $ans['say']) . '<Hangup/>');
	}
	nalb_twiml(nalb_gather($ans['say']));
}

function nalb_send_link($st) {
	$c = nalb_voice_cfg();
	$to = $st['fields']['email'];
	$name = $st['fields']['name'] ?? '';
	$co = $c['company'] ?? 'NA Developers';
	$body = "Hi" . ($name ? " $name" : '') . ",\n\nThanks for calling $co. As promised, here's the link to book your free 15-minute call with "
		. ($c['owner_name'] ?? 'Awais') . ":\n\n" . ($c['calendly'] ?? '') . "\n\nPick any time that suits you.\n\n"
		. ($c['owner_name'] ?? 'Awais') . "\n$co · Wix Legend Partner\n" . ($c['website'] ?? home_url());
	$headers = array('Reply-To: ' . ($c['owner_email'] ?? get_option('admin_email')));
	return (bool) wp_mail($to, "Your free 15-minute call with $co", $body, $headers);
}

/** Call finished: save it, email the owner a summary. */
function nalb_voice_status(WP_REST_Request $req) {
	if (!nalb_twilio_ok($req)) {
		return new WP_Error('nalb_forbidden', 'Bad signature', array('status' => 403));
	}
	if ((string) $req->get_param('CallStatus') !== 'completed') {
		return array('ok' => true);
	}
	nalb_voice_finish((string) $req->get_param('CallSid'), (string) $req->get_param('From'),
		(int) $req->get_param('CallDuration'), '');
	return array('ok' => true);
}

function nalb_voice_vm(WP_REST_Request $req) {
	if (!nalb_twilio_ok($req)) {
		return new WP_Error('nalb_forbidden', 'Bad signature', array('status' => 403));
	}
	$sid = (string) $req->get_param('CallSid');
	$st = nalb_state_get($sid) ?: array('from' => (string) $req->get_param('From'), 'turns' => array(), 'fields' => array(), 'lead' => null);
	$st['recording'] = esc_url_raw((string) $req->get_param('RecordingUrl'));
	$st['outcome'] = 'voicemail';
	nalb_state_put($sid, $st);
	nalb_twiml(nalb_say('Thank you. We will call you back soon. Goodbye!') . '<Hangup/>');
}

function nalb_voice_finish($sid, $from, $duration, $unused) {
	global $wpdb;
	if ($wpdb->get_var($wpdb->prepare("SELECT id FROM " . nalb_t('calls_in') . " WHERE call_sid=%s", $sid))) {
		return;
	}
	$st = nalb_state_get($sid) ?: array('from' => $from, 'turns' => array(), 'fields' => array(), 'lead' => null, 'outcome' => 'hung_up');
	$c = nalb_voice_cfg();
	$lead = $st['lead'] ?? null;
	$f = $st['fields'] ?? array();
	$lines = array();
	foreach ($st['turns'] as $t) {
		$lines[] = ($t['role'] === 'ava' ? 'Ava: ' : 'Caller: ') . $t['text'];
	}
	$data = array(
		'from' => $from, 'duration' => $duration, 'outcome' => $st['outcome'] ?? 'other',
		'fields' => $f, 'lead_name' => $lead['name'] ?? '', 'link_sent' => !empty($st['link_sent']),
		'recording' => $st['recording'] ?? '', 'transcript' => implode("\n", $lines),
	);
	$wpdb->insert(nalb_t('calls_in'), array('call_sid' => $sid, 'from_num' => $from, 'domain' => $lead['domain'] ?? '',
		'data' => wp_json_encode($data), 'created_at' => current_time('mysql')));
	$who = ($f['name'] ?? '') ?: ($lead['name'] ?? $from);
	$sum = "Caller: $who ($from)\nBusiness: " . (($f['business'] ?? '') ?: ($lead['name'] ?? '-')) . "\nWebsite: " . (($f['website'] ?? '') ?: ($lead['domain'] ?? '-'))
		. "\nEmail: " . ($f['email'] ?? '-') . "\nNeeds: " . ($f['need'] ?? '-') . "\nCall back: " . ($f['callback_time'] ?? '-')
		. "\nOutcome: " . $data['outcome'] . ($data['link_sent'] ? ' (booking link emailed)' : '') . "\nLength: {$duration}s"
		. ($data['recording'] ? "\nVoicemail: " . $data['recording'] : '') . "\n\n--- Transcript ---\n" . $data['transcript'];
	wp_mail($c['owner_email'] ?? get_option('admin_email'), "Ava took a call: $who", $sum);
}
