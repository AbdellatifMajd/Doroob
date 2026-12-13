<?php

namespace App\Http\Controllers;

use App\Models\User;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Hash;
use Illuminate\Validation\Rules\Password;
use Illuminate\Validation\ValidationException;

/**
 * Authentification de l'application mobile par jeton (Laravel Sanctum).
 *
 * Le mobile envoie ensuite le jeton dans l'en-tête :
 *   Authorization: Bearer <token>
 */
class AuthController extends Controller
{
    /** Création de compte : renvoie l'utilisateur et un jeton. */
    public function register(Request $request): JsonResponse
    {
        $data = $request->validate([
            'name' => ['required', 'string', 'max:255'],
            'email' => ['required', 'string', 'email', 'max:255', 'unique:users,email'],
            'password' => ['required', 'string', Password::min(8)],
        ]);

        $user = User::create([
            'name' => $data['name'],
            'email' => strtolower($data['email']),
            'password' => $data['password'], // haché automatiquement (cast "hashed")
        ]);

        return response()->json([
            'user' => $user,
            'token' => $this->issueToken($request, $user),
        ], 201);
    }

    /** Connexion : renvoie l'utilisateur et un nouveau jeton. */
    public function login(Request $request): JsonResponse
    {
        $data = $request->validate([
            'email' => ['required', 'string', 'email'],
            'password' => ['required', 'string'],
        ]);

        $user = User::where('email', strtolower($data['email']))->first();

        if (! $user || ! Hash::check($data['password'], $user->password)) {
            throw ValidationException::withMessages([
                'email' => ['Incorrect email or password.'],
            ]);
        }

        return response()->json([
            'user' => $user,
            'token' => $this->issueToken($request, $user),
        ]);
    }

    /** Utilisateur connecté (vérifie que le jeton est encore valide). */
    public function me(Request $request): JsonResponse
    {
        return response()->json(['user' => $request->user()]);
    }

    /** Déconnexion : révoque le jeton utilisé pour cette requête. */
    public function logout(Request $request): JsonResponse
    {
        $request->user()->currentAccessToken()->delete();

        return response()->json(['message' => 'Logged out.']);
    }

    private function issueToken(Request $request, User $user): string
    {
        $device = $request->input('device_name', 'mobile');

        return $user->createToken(substr((string) $device, 0, 255))->plainTextToken;
    }
}
