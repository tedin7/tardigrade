#!/usr/bin/env perl
# perl_bench.pl — Perl 5 regex competitor (models pgBadger) for tardigrade benchmarks.
# Exact canonical parity with src/bench_mode.blood, routes.blood, scrub.blood, tables.blood.
use strict;
use warnings;
use Time::HiRes qw(clock_gettime CLOCK_MONOTONIC);

my $ROUTE_MIN = 5;
my $MAX_SEGMENTS = 6;
my $IDENTITY_CHARS = 700;
my $TITLE_MAX = 400;
my $NAMES_MAX = 160;

my %NAMES_WORDS = map { $_ => 1 } qw(
    player players clan clans u member members team teams giocatore giocatori
    joueur joueurs spieler gracz speler station stations stazione stazioni gare gares
    bahnhof estacion stacja comune comuni commune city citta
    user users profile profiles account accounts utente utenti profilo profili
    benutzer nutzer profil konto utilisateur utilisateurs compte uzytkownik uzytkownicy
    gebruiker gebruikers profiel profielen
    reset token verify invite share password confirm activate unsubscribe reimposta
    verifica invito invita condividi zurucksetzen zuruecksetzen passwort verifizieren
    bestaetigen einladung einladen teilen reinitialiser reinitialisation verifier invitation
    inviter partager partage weryfikacja zaproszenie udostepnij herstellen wachtwoord
    verifieren uitnodiging uitnodigen delen
);
my %VERB_WORDS = map { $_ => 1 } qw(
    search list top new all me stats history live settings login logout
    register edit delete request session
);
my %RESERVED_SQL = map { $_ => 1 } qw(select set of skip nowait unnest values where the);
my %TAKES_FROM = map { $_ => 1 } qw(extract substring trim overlay);

my @B3_IV = (
    0x6A09E667, 0xBB67AE85, 0x3C6EF372, 0xA54FF53A,
    0x510E527F, 0x9B05688C, 0x1F83D9AB, 0x5BE0CD19,
);

sub b3_compress {
    my ($cv, $block, $blen, $ctr_lo, $ctr_hi, $flags) = @_;
    use integer;
    my $M = 0xFFFFFFFF;
    my $pad = 64 - length($block);
    $block .= ("\x00" x $pad) if $pad > 0;
    my ($m0,$m1,$m2,$m3,$m4,$m5,$m6,$m7,$m8,$m9,$m10,$m11,$m12,$m13,$m14,$m15) = unpack("V16", $block);
    my ($s0,$s1,$s2,$s3,$s4,$s5,$s6,$s7) = @$cv;
    my ($s8,$s9,$s10,$s11) = (0x6A09E667, 0xBB67AE85, 0x3C6EF372, 0xA54FF53A);
    my ($s12,$s13,$s14,$s15) = ($ctr_lo, $ctr_hi, $blen, $flags);

    for my $r (0..6) {
        my $t;
        $s0 = ($s0 + $s4 + $m0) & $M; $t = ($s12 ^ $s0) & $M; $s12 = (($t >> 16) & 0xFFFF) | (($t << 16) & $M);
        $s8 = ($s8 + $s12) & $M;      $t = ($s4 ^ $s8) & $M;  $s4  = (($t >> 12) & 0xFFFFF) | (($t << 20) & $M);
        $s0 = ($s0 + $s4 + $m1) & $M; $t = ($s12 ^ $s0) & $M; $s12 = (($t >> 8) & 0xFFFFFF) | (($t << 24) & $M);
        $s8 = ($s8 + $s12) & $M;      $t = ($s4 ^ $s8) & $M;  $s4  = (($t >> 7) & 0x1FFFFFF) | (($t << 25) & $M);

        $s1 = ($s1 + $s5 + $m2) & $M; $t = ($s13 ^ $s1) & $M; $s13 = (($t >> 16) & 0xFFFF) | (($t << 16) & $M);
        $s9 = ($s9 + $s13) & $M;      $t = ($s5 ^ $s9) & $M;  $s5  = (($t >> 12) & 0xFFFFF) | (($t << 20) & $M);
        $s1 = ($s1 + $s5 + $m3) & $M; $t = ($s13 ^ $s1) & $M; $s13 = (($t >> 8) & 0xFFFFFF) | (($t << 24) & $M);
        $s9 = ($s9 + $s13) & $M;      $t = ($s5 ^ $s9) & $M;  $s5  = (($t >> 7) & 0x1FFFFFF) | (($t << 25) & $M);

        $s2 = ($s2 + $s6 + $m4) & $M; $t = ($s14 ^ $s2) & $M; $s14 = (($t >> 16) & 0xFFFF) | (($t << 16) & $M);
        $s10 = ($s10 + $s14) & $M;    $t = ($s6 ^ $s10) & $M; $s6  = (($t >> 12) & 0xFFFFF) | (($t << 20) & $M);
        $s2 = ($s2 + $s6 + $m5) & $M; $t = ($s14 ^ $s2) & $M; $s14 = (($t >> 8) & 0xFFFFFF) | (($t << 24) & $M);
        $s10 = ($s10 + $s14) & $M;    $t = ($s6 ^ $s10) & $M; $s6  = (($t >> 7) & 0x1FFFFFF) | (($t << 25) & $M);

        $s3 = ($s3 + $s7 + $m6) & $M; $t = ($s15 ^ $s3) & $M; $s15 = (($t >> 16) & 0xFFFF) | (($t << 16) & $M);
        $s11 = ($s11 + $s15) & $M;    $t = ($s7 ^ $s11) & $M; $s7  = (($t >> 12) & 0xFFFFF) | (($t << 20) & $M);
        $s3 = ($s3 + $s7 + $m7) & $M; $t = ($s15 ^ $s3) & $M; $s15 = (($t >> 8) & 0xFFFFFF) | (($t << 24) & $M);
        $s11 = ($s11 + $s15) & $M;    $t = ($s7 ^ $s11) & $M; $s7  = (($t >> 7) & 0x1FFFFFF) | (($t << 25) & $M);

        $s0 = ($s0 + $s5 + $m8) & $M; $t = ($s15 ^ $s0) & $M; $s15 = (($t >> 16) & 0xFFFF) | (($t << 16) & $M);
        $s10 = ($s10 + $s15) & $M;    $t = ($s5 ^ $s10) & $M; $s5  = (($t >> 12) & 0xFFFFF) | (($t << 20) & $M);
        $s0 = ($s0 + $s5 + $m9) & $M; $t = ($s15 ^ $s0) & $M; $s15 = (($t >> 8) & 0xFFFFFF) | (($t << 24) & $M);
        $s10 = ($s10 + $s15) & $M;    $t = ($s5 ^ $s10) & $M; $s5  = (($t >> 7) & 0x1FFFFFF) | (($t << 25) & $M);

        $s1 = ($s1 + $s6 + $m10) & $M; $t = ($s12 ^ $s1) & $M; $s12 = (($t >> 16) & 0xFFFF) | (($t << 16) & $M);
        $s11 = ($s11 + $s12) & $M;     $t = ($s6 ^ $s11) & $M; $s6  = (($t >> 12) & 0xFFFFF) | (($t << 20) & $M);
        $s1 = ($s1 + $s6 + $m11) & $M; $t = ($s12 ^ $s1) & $M; $s12 = (($t >> 8) & 0xFFFFFF) | (($t << 24) & $M);
        $s11 = ($s11 + $s12) & $M;     $t = ($s6 ^ $s11) & $M; $s6  = (($t >> 7) & 0x1FFFFFF) | (($t << 25) & $M);

        $s2 = ($s2 + $s7 + $m12) & $M; $t = ($s13 ^ $s2) & $M; $s13 = (($t >> 16) & 0xFFFF) | (($t << 16) & $M);
        $s8 = ($s8 + $s13) & $M;       $t = ($s7 ^ $s8) & $M;  $s7  = (($t >> 12) & 0xFFFFF) | (($t << 20) & $M);
        $s2 = ($s2 + $s7 + $m13) & $M; $t = ($s13 ^ $s2) & $M; $s13 = (($t >> 8) & 0xFFFFFF) | (($t << 24) & $M);
        $s8 = ($s8 + $s13) & $M;       $t = ($s7 ^ $s8) & $M;  $s7  = (($t >> 7) & 0x1FFFFFF) | (($t << 25) & $M);

        $s3 = ($s3 + $s4 + $m14) & $M; $t = ($s14 ^ $s3) & $M; $s14 = (($t >> 16) & 0xFFFF) | (($t << 16) & $M);
        $s9 = ($s9 + $s14) & $M;       $t = ($s4 ^ $s9) & $M;  $s4  = (($t >> 12) & 0xFFFFF) | (($t << 20) & $M);
        $s3 = ($s3 + $s4 + $m15) & $M; $t = ($s14 ^ $s3) & $M; $s14 = (($t >> 8) & 0xFFFFFF) | (($t << 24) & $M);
        $s9 = ($s9 + $s14) & $M;       $t = ($s4 ^ $s9) & $M;  $s4  = (($t >> 7) & 0x1FFFFFF) | (($t << 25) & $M);

        if ($r < 6) {
            ($m0,$m1,$m2,$m3,$m4,$m5,$m6,$m7,$m8,$m9,$m10,$m11,$m12,$m13,$m14,$m15) =
                ($m2,$m6,$m3,$m10,$m7,$m0,$m4,$m13,$m1,$m11,$m12,$m5,$m9,$m14,$m15,$m8);
        }
    }
    return [
        ($s0 ^ $s8) & $M, ($s1 ^ $s9) & $M, ($s2 ^ $s10) & $M, ($s3 ^ $s11) & $M,
        ($s4 ^ $s12) & $M, ($s5 ^ $s13) & $M, ($s6 ^ $s14) & $M, ($s7 ^ $s15) & $M,
    ];
}

sub blake3_hex12 {
    my ($data) = @_;
    my $n = length($data);
    if ($n <= 1024) {
        my $cv = \@B3_IV;
        if ($n == 0) {
            $cv = b3_compress($cv, "", 0, 0, 0, 1 | 2 | 8);
            return substr(unpack("H*", pack("V2", $cv->[0], $cv->[1])), 0, 12);
        }
        my $pos = 0;
        while ($pos < $n) {
            my $blk = substr($data, $pos, 64);
            my $fl = ($pos == 0 ? 1 : 0) | ($pos + 64 >= $n ? (2 | 8) : 0);
            $cv = b3_compress($cv, $blk, length($blk), 0, 0, $fl);
            $pos += 64;
        }
        return substr(unpack("H*", pack("V2", $cv->[0], $cv->[1])), 0, 12);
    }
    my @stack;
    my $chunks = int(($n + 1023) / 1024);
    for (my $ci = 0; $ci < $chunks; $ci++) {
        my $chunk = substr($data, $ci * 1024, 1024);
        my $clen = length($chunk);
        my $is_last = ($ci == $chunks - 1);
        my $cv = \@B3_IV;
        my $pos = 0;
        while ($pos < $clen) {
            my $blk = substr($chunk, $pos, 64);
            my $fl = ($pos == 0 ? 1 : 0);
            if ($pos + 64 >= $clen) {
                $fl |= 2;
                $fl |= 8 if $is_last && !@stack;
            }
            $cv = b3_compress($cv, $blk, length($blk), $ci, 0, $fl);
            $pos += 64;
        }
        if (!$is_last) {
            my $tc = $ci + 1;
            while (($tc & 1) == 0) {
                my $left = pop @stack;
                $cv = b3_compress(\@B3_IV, pack("V16", @$left, @$cv), 64, 0, 0, 4);
                $tc >>= 1;
            }
            push @stack, $cv;
        } else {
            while (@stack > 1) {
                my $left = pop @stack;
                $cv = b3_compress(\@B3_IV, pack("V16", @$left, @$cv), 64, 0, 0, 4);
            }
            my $left = pop @stack;
            $cv = b3_compress(\@B3_IV, pack("V16", @$left, @$cv), 64, 0, 0, 4 | 8);
            return substr(unpack("H*", pack("V2", $cv->[0], $cv->[1])), 0, 12);
        }
    }
}

sub is_opaque {
    my ($w) = @_;
    my $n = length($w);
    return 0 if $n < 12 || index($w, "-") >= 0 || index($w, "_") >= 0;
    return 1 if $w =~ /\A[a-f]+\z/;
    return 1 if $w =~ /[^aeiouy]{6}/;
    my $v = ($w =~ tr/aeiouy/aeiouy/);
    return ($v * 4 < $n) ? 1 : 0;
}

sub segment_shape {
    my ($p) = @_;
    return "{x}" if $p =~ /\A[0-9]+\z/;
    return $p if $p =~ /\Av[0-9]\z/;
    return "{x}" if length($p) > 32;
    return "{x}" if $p =~ /[^a-z_.-]/;
    if (index($p, ".") >= 0) {
        return "{x}" unless $p =~ /\.(?:json|xml|txt|php|html)\z/;
    }
    my ($head) = split(/\./, $p, 2);
    return "{x}" if is_opaque($head);
    return $p;
}

sub names_follow {
    my ($w) = @_;
    return 1 if $NAMES_WORDS{$w};
    (my $tmp = $w) =~ tr/_/-/;
    for my $p (split(/-/, $tmp)) {
        return 1 if $NAMES_WORDS{$p};
    }
    return 0;
}

sub route_of {
    my ($path) = @_;
    my @out;
    for my $p (split(/\//, $path)) {
        next if $p eq "";
        if (@out == $MAX_SEGMENTS) {
            push @out, "...";
            last;
        }
        my $sh = segment_shape($p);
        my $named = ($sh eq $p && @out > 0 && names_follow($out[-1]) && !$VERB_WORDS{$p} && !names_follow($p));
        push @out, ($named ? "{x}" : $sh);
    }
    return @out ? "/" . join("/", @out) : "/";
}

sub bench_logs {
    my ($path) = @_;
    open(my $fh, "<:raw", $path) or die "cannot read $path: $!";
    local $/;
    my $content = <$fh>;
    close($fh);
    my $total_bytes = length($content);
    my $t0 = clock_gettime(CLOCK_MONOTONIC);
    my $lines = 0;
    my $kept = 0;
    my %groups;

    my $pos = 0;
    my $len = length($content);
    while ($pos < $len) {
        my $nl = index($content, "\n", $pos);
        my $end = ($nl < 0) ? $len : $nl;
        if ($end > $pos) {
            $lines++;
            my $line = substr($content, $pos, $end - $pos);
            if (length($line) >= 20 && $line =~ /"[^ ]+ ([^ ?#]+)(?:[?#][^ ]*)? [^"]*" (\d{3}).*? rt=([0-9]+(?:\.[0-9]*)?)/) {
                my ($rp, $st, $rts) = ($1, $2, $3);
                if ($st ne "499" && $st ne "101"
                    && $rp ne ""
                    && $rp !~ /\.(?:js|css|png|jpg|svg|ico|woff2|map|webp|avif)\z/i
                    && $rp !~ m{/(?:ws|sse|stream)}
                    && $line !~ /(?:bot|crawl|spider|curl|python|wget|headless|scanner)/i) {
                    my $ms;
                    if (index($rts, ".") >= 0) {
                        my ($w, $fr) = split(/\./, $rts, 2);
                        $w = 0 if $w eq "";
                        $fr = substr($fr . "000", 0, 3);
                        $ms = $w * 1000 + int($fr);
                    } else {
                        $ms = int($rts) * 1000;
                    }
                    $kept++;
                    push @{ $groups{route_of($rp)} }, $ms;
                }
            }
        }
        $pos = $end + 1;
    }

    my $routes = 0;
    my $top_p95 = 0;
    for my $arr (values %groups) {
        my $cnt = scalar(@$arr);
        next if $cnt < $ROUTE_MIN;
        $routes++;
        my @s = sort { $a <=> $b } @$arr;
        my $rank = int(($cnt * 95 + 99) / 100);
        my $p95 = $s[$rank - 1];
        $top_p95 = $p95 if $p95 > $top_p95;
    }
    my $ms_elapsed = (clock_gettime(CLOCK_MONOTONIC) - $t0) * 1000.0;
    printf qq({"engine":"perl5-regex","lines":%d,"bytes":%d,"kept":%d,"routes":%d,"top_p95_ms":%d,"parse_ms":%.3f}\n),
        $lines, $total_bytes, $kept, $routes, $top_p95, $ms_elapsed;
}

sub scrub_sql_re {
    my ($sql) = @_;
    my $n = length($sql);
    my $out = "";
    my $pos = 0;
    my $last_ch = "";
    while ($pos < $n) {
        pos($sql) = $pos;
        if ($sql =~ /\G([^'"\$\/\- \t\n\r0-9]+)/gc) {
            my $lit = $1;
            $out .= $lit;
            $last_ch = substr($lit, -1);
            $pos = pos($sql);
        } elsif ($sql =~ /\G'(?:[^'\\]+|\\.|'')*'?/gc) {
            $out .= "?";
            $last_ch = "?";
            $pos = pos($sql);
        } elsif ($sql =~ /\G\$([A-Za-z0-9_]*)\$/gc) {
            my $inner = $1;
            my $tok = '$' . $inner . '$';
            if (length($inner) > 0 && substr($inner, 0, 1) =~ /[0-9]/) {
                my $keep = '$' . $inner;
                $out .= $keep;
                $last_ch = substr($keep, -1);
                $pos = pos($sql) - 1;
            } else {
                my $ep = index($sql, $tok, pos($sql));
                $out .= "?";
                $last_ch = "?";
                $pos = ($ep < 0) ? $n : $ep + length($tok);
            }
        } elsif ($sql =~ /\G\$([A-Za-z0-9_]*)/gc) {
            my $keep = '$' . $1;
            $out .= $keep;
            $last_ch = substr($keep, -1);
            $pos = pos($sql);
        } elsif ($sql =~ /\G"[^"]*"?/gc) {
            my $lit = substr($sql, $pos, pos($sql) - $pos);
            $out .= $lit;
            $last_ch = substr($lit, -1);
            $pos = pos($sql);
        } elsif ($sql =~ /\G\/\*(?:[^*]+|\*(?!\/))*(?:\*\/|\z)/gc) {
            if ($out ne "" && $last_ch ne " ") {
                $out .= " ";
                $last_ch = " ";
            }
            $pos = pos($sql);
        } elsif ($sql =~ /\G--[^\n]*/gc) {
            if ($out ne "" && $last_ch ne " ") {
                $out .= " ";
                $last_ch = " ";
            }
            $pos = pos($sql);
        } elsif ($sql =~ /\G[ \t\n\r]+/gc) {
            if ($out ne "" && $last_ch ne " ") {
                $out .= " ";
                $last_ch = " ";
            }
            $pos = pos($sql);
        } elsif ($sql =~ /\G([0-9][A-Za-z0-9_.]*)/gc) {
            my $tok = $1;
            if ($out ne "" && $last_ch =~ /[A-Za-z0-9_\$]/) {
                $out .= $tok;
                $last_ch = substr($tok, -1);
            } else {
                $out .= "?";
                $last_ch = "?";
            }
            $pos = pos($sql);
        } else {
            my $ch = substr($sql, $pos, 1);
            $out .= $ch;
            $last_ch = $ch;
            $pos++;
        }
    }
    $out =~ s/\A\s+//;
    $out =~ s/\s+\z//;
    return $out;
}

sub query_identity {
    my ($scrubbed) = @_;
    my $text = substr($scrubbed, 0, $IDENTITY_CHARS);
    $text =~ s/\$[0-9]+/?/g;
    for my $pair (["?, ?", "?"], ["?,?", "?"], ["(?), (?)", "(?)"], ["(?),(?)", "(?)"]) {
        my ($long, $short) = @$pair;
        while ((my $idx = index($text, $long)) >= 0) {
            $text =~ s/\Q$long\E/$short/g;
        }
    }
    return $text;
}

sub query_title {
    my ($sql) = @_;
    return $sql if length($sql) <= $TITLE_MAX;
    my @words;
    my $cur = "";
    my $quoted = 0;
    my $n = length($sql);
    for (my $i = 0; $i < $n; $i++) {
        my $c = substr($sql, $i, 1);
        $quoted = !$quoted if $c eq '"';
        if ($quoted || $c =~ /[A-Za-z0-9_.\$"]/ || ord($c) >= 128) {
            $cur .= $c;
        } else {
            if ($cur ne "") { push @words, $cur; $cur = ""; }
            push @words, $c if $c eq "(" || $c eq ")" || $c eq ",";
        }
    }
    push @words, $cur if $cur ne "";
    my %own;
    for (my $i = 1; $i < @words; $i++) {
        next if lc($words[$i]) ne "as";
        my $at = $i + 1;
        $at++ while $at < @words && (lc($words[$at]) eq "not" || lc($words[$at]) eq "materialized");
        next if $at >= @words || $words[$at] ne "(";
        my $nm = $i - 1;
        if ($words[$nm] eq ")") {
            $nm-- while $nm > 0 && $words[$nm] ne "(";
            $nm-- if $nm > 0;
        }
        $own{lc($words[$nm])} = 1;
    }
    my (@opened, %named, @rlist);
    for (my $i = 0; $i < @words; $i++) {
        my $w = lc($words[$i]);
        my $before = $i > 0 ? lc($words[$i - 1]) : "";
        if ($w eq "(") {
            push @opened, $before;
        } elsif ($w eq ")") {
            pop @opened if @opened;
        } elsif ($w eq "from" || $w eq "join" || $w eq "into" || $w eq "update") {
            next if $w eq "from" && ($before eq "distinct" || (@opened && $TAKES_FROM{$opened[-1]}));
            my $at = $i + 1;
            $at++ if $at < @words && (lc($words[$at]) eq "only" || lc($words[$at]) eq "lateral");
            next if $at >= @words;
            my $nm = $words[$at];
            my $low = lc($nm);
            my $called = ($w ne "into" && $at + 1 < @words && $words[$at + 1] eq "(");
            next if $called || $nm !~ /\A[A-Za-z_"\x80-\xff]/ || $RESERVED_SQL{$low} || $own{$low} || $named{$nm};
            push @rlist, uc($w) . " " . $nm;
            $named{$nm} = 1;
        }
    }
    my $reads = "";
    for my $one (@rlist) {
        last if length($reads) + length($one) > $NAMES_MAX;
        $reads .= " " . $one;
    }
    return substr($sql, 0, $TITLE_MAX - 3) . "..." if $reads eq "";
    my $lim = $TITLE_MAX - length($reads) - 6;
    $lim = $n if $n < $lim;
    my $end = $lim;
    $end-- while $end > 0 && $end < $n && substr($sql, $end, 1) ne " ";
    my $head = substr($sql, 0, $end);
    $head =~ s/\A\s+//; $head =~ s/\s+\z//;
    return "$head (...)$reads";
}

sub bench_sql {
    my ($path) = @_;
    open(my $fh, "<:raw", $path) or die "cannot read $path: $!";
    local $/;
    my $content = <$fh>;
    close($fh);
    my $total_bytes = length($content);
    my $t0 = clock_gettime(CLOCK_MONOTONIC);
    my $queries = 0;
    my %shapes;
    my $sink = 0;
    my $pos = 0;
    my $len = length($content);
    while ($pos < $len) {
        my $nl = index($content, "\n", $pos);
        my $end = ($nl < 0) ? $len : $nl;
        if ($end > $pos) {
            $queries++;
            my $line = substr($content, $pos, $end - $pos);
            my $sc = scrub_sql_re($line);
            my $id = query_identity($sc);
            $sink += length(query_title($sc));
            my $fp = blake3_hex12("bench/pg\nquery\n$id");
            $shapes{$fp} = 1;
        }
        $pos = $end + 1;
    }
    my $ms_elapsed = (clock_gettime(CLOCK_MONOTONIC) - $t0) * 1000.0;
    printf qq({"engine":"perl5-regex","queries":%d,"bytes":%d,"unique_shapes":%d,"parse_ms":%.3f}\n),
        $queries, $total_bytes, scalar(keys %shapes), $ms_elapsed;
}

if (@ARGV != 2 || ($ARGV[0] ne "--logs" && $ARGV[0] ne "--sql")) {
    print STDERR "usage: perl_bench.pl --logs|--sql <file>\n";
    exit 2;
}
if ($ARGV[0] eq "--logs") { bench_logs($ARGV[1]); } else { bench_sql($ARGV[1]); }
